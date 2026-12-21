from django.contrib.auth import get_user_model
from rest_framework import generics, mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView
from drf_spectacular.utils import extend_schema

from .audit import AuditMixin, audited_update, record, snapshot
from .models import AuditLog, Role
from .permissions import CEOOnly, RolePermission
from .roles import has_role, is_ceo
from .serializers import (AccessTokenSerializer, AuditLogSerializer, ChangePasswordSerializer, DirectoryUserSerializer, LoginSerializer,
                          MeSerializer, UserMiniSerializer, UserSerializer)

User = get_user_model()


def client_ip(request):
    """The address our nginx saw, per REST_FRAMEWORK['NUM_PROXIES'] (same rule as the throttle)."""
    return ScopedRateThrottle().get_ident(request)


class LoginView(TokenObtainPairView):
    """Sign-in with a per-IP throttle, a per-username lockout counted in the database, and every attempt in the
    audit log (audit B1-03, B2-11)."""
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request, *args, **kwargs):
        from datetime import timedelta

        from django.conf import settings
        from django.utils import timezone
        login = str(request.data.get('username') or '').strip().lower()[:150]
        ip = client_ip(request)
        since = timezone.now() - timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
        failures = AuditLog.objects.filter(action=AuditLog.Action.LOGIN, model='auth.login', object_repr=login,
                                           changes__result='failed', created_at__gte=since).count()
        if login and failures >= settings.LOGIN_LOCKOUT_ATTEMPTS:
            self._log(None, login, ip, 'locked')
            return Response({'detail': f'Too many failed attempts. Try again in {settings.LOGIN_LOCKOUT_MINUTES} '
                                       'minutes or ask the CEO to reset your password.'}, status=429)
        try:
            response = super().post(request, *args, **kwargs)
        except Exception:
            self._log(None, login, ip, 'failed')
            raise
        user = User.objects.select_related('profile').filter(pk=self._user_id(response)).first()
        self._log(user, login, ip, 'ok')
        if user is not None and hasattr(user, 'profile'):
            response.data['must_change_password'] = user.profile.must_change_password
        return response

    @staticmethod
    def _user_id(response):
        from rest_framework_simplejwt.tokens import AccessToken
        return AccessToken(response.data['access'])['user_id']

    def _log(self, user, login, ip, result):
        AuditLog.objects.create(actor=user, action=AuditLog.Action.LOGIN, model='auth.login',
                                object_id=str(user.pk) if user else '', object_repr=login,
                                changes={'result': result, 'ip': ip,
                                         'agent': self.request.META.get('HTTP_USER_AGENT', '')[:200]})


class LogoutView(APIView):
    """Blacklist this device's refresh token; `everywhere: true` ends every session of the user (B1-04)."""
    def post(self, request):
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import RefreshToken

        from .authentication import end_sessions
        if str(request.data.get('everywhere', '')).lower() in ('true', '1'):
            end_sessions(request.user)
            record(request.user, AuditLog.Action.UPDATE, request.user, {'sessions': 'ended everywhere'})
            return Response(status=status.HTTP_204_NO_CONTENT)
        try:
            token = RefreshToken(request.data.get('refresh') or '')
        except TokenError:
            return Response(status=status.HTTP_204_NO_CONTENT)  # already invalid: nothing to end
        if str(token.get('user_id')) != str(request.user.pk):
            return Response({'detail': 'This is not your session.'}, status=400)
        token.blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)


def user_snapshot(user):
    """User and profile in one dict so role, branch and commission-rate changes are audited (audit B2-01)."""
    data = snapshot(user)
    profile = getattr(user, 'profile', None)
    if profile is not None:
        profile.refresh_from_db()
        data.update({f'profile.{k}': v for k, v in snapshot(profile).items() if k not in ('id', 'user')})
    return data


class UserAuditMixin(AuditMixin):
    def audit_snapshot(self, instance):
        return user_snapshot(instance)

    def audit_extra(self, serializer):
        return {'password': 'changed'} if serializer.validated_data.get('password') else {}


class MeView(UserAuditMixin, generics.RetrieveUpdateAPIView):
    serializer_class = MeSerializer

    def get_object(self):
        return User.objects.select_related('profile').get(pk=self.request.user.pk)


class ChangePasswordView(APIView):
    def post(self, request):
        s = ChangePasswordSerializer(data=request.data, context={'request': request})
        s.is_valid(raise_exception=True)
        from .authentication import end_sessions, issue_tokens
        from .models import Profile
        request.user.set_password(s.validated_data['new_password'])
        request.user.save()
        Profile.objects.filter(user=request.user).update(must_change_password=False)
        # Every other device is signed out; this one gets a fresh pair (audit B1-04).
        end_sessions(request.user)
        record(request.user, AuditLog.Action.UPDATE, request.user, {'password': 'changed', 'sessions': 'ended'})
        return Response(issue_tokens(request.user))


class PeoplePermission(RolePermission):
    read_roles = None
    write_roles = {Role.CEO, Role.HR}
    delete_roles = {Role.CEO}


class UserViewSet(UserAuditMixin, viewsets.ModelViewSet):
    """Team directory. Everyone reads; CEO manages; HR edits people details (not roles)."""
    permission_classes = [PeoplePermission]
    search_fields = ['username', 'first_name', 'last_name', 'email', 'profile__skills', 'profile__job_title']
    filterset_fields = {'profile__role': ['exact'], 'profile__branch': ['exact'], 'is_active': ['exact']}
    ordering_fields = ['first_name', 'date_joined', 'last_login']

    def get_queryset(self):
        return User.objects.select_related('profile').order_by('first_name', 'username')

    def get_serializer_class(self):
        if self.action == 'mini':
            return UserMiniSerializer
        if not has_role(self.request.user, {Role.CEO, Role.HR}):
            return DirectoryUserSerializer
        return UserSerializer

    def create(self, request, *args, **kwargs):
        if not is_ceo(request.user):
            return Response({'detail': 'Only the CEO can add team members.'}, status=403)
        return super().create(request, *args, **kwargs)

    def perform_destroy(self, instance):
        # People are deactivated, never deleted: their records must keep an owner (constitution III/IV).
        from .authentication import end_sessions
        instance.is_active = False
        instance.save(update_fields=['is_active'])
        end_sessions(instance)
        record(self.request.user, AuditLog.Action.UPDATE, instance, {'is_active': [True, False]})

    @extend_schema(description='id, name and role of every active user: use it to find assignee/owner ids.')
    @action(detail=False, methods=['get'])
    def mini(self, request):
        qs = self.filter_queryset(self.get_queryset().filter(is_active=True))
        return Response(UserMiniSerializer(qs[:500], many=True).data)


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [CEOOnly]
    serializer_class = AuditLogSerializer
    filterset_fields = ['model', 'action', 'actor', 'object_id']
    search_fields = ['object_repr', 'model']

    def get_queryset(self):
        return AuditLog.objects.select_related('actor')


class AccessTokenViewSet(AuditMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Personal access tokens (spec 003 §6). Users manage their own; CEO/HR see and revoke everyone's.

    The clear token appears only in the create response. A request authenticated by a token cannot create
    tokens, so a leaked token cannot mint new ones.
    """

    serializer_class = AccessTokenSerializer
    filterset_fields = ['user', 'scope']
    pagination_class = None

    def get_queryset(self):
        from .models import PersonalAccessToken
        qs = PersonalAccessToken.objects.select_related('user')
        return qs if is_ceo(self.request.user) else qs.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        from rest_framework.exceptions import PermissionDenied

        from .models import PersonalAccessToken
        if isinstance(request.auth, PersonalAccessToken):
            raise PermissionDenied('Access tokens cannot create other tokens. Sign in to the web app.')
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        row, token = PersonalAccessToken.issue(request.user, d['name'], d.get('scope', 'write'),
                                               d['days'] if 'days' in d else 90)
        record(request.user, AuditLog.Action.CREATE, row, snapshot(row))
        return Response({**self.get_serializer(row).data, 'token': token}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def revoke(self, request, pk=None):
        from django.utils import timezone
        row = self.get_object()
        if not row.revoked_at:
            audited_update(request.user, row, revoked_at=timezone.now())
        return Response(self.get_serializer(row).data)


class HealthView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        from django.db import connection
        with connection.cursor() as c:
            c.execute('SELECT 1')
        return Response({'status': 'ok'})


class CompanySettingsView(generics.RetrieveUpdateAPIView):
    """GET for everyone signed in (it is what documents print); changes by the CEO only (audit F8-01)."""
    from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_permissions(self):
        return [permissions.IsAuthenticated()] if self.request.method in permissions.SAFE_METHODS else [CEOOnly()]

    def get_serializer_class(self):
        from .serializers import CompanySettingsSerializer
        return CompanySettingsSerializer

    def get_object(self):
        from .models import CompanySettings
        return CompanySettings.load()

    def perform_update(self, serializer):
        from .audit import diff
        before = snapshot(serializer.instance)
        obj = serializer.save()
        changes = diff(before, snapshot(obj))
        changes.pop('updated_at', None)
        if changes:
            record(self.request.user, AuditLog.Action.UPDATE, obj, changes)


class CompanyLogoView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from django.conf import settings
        from django.http import FileResponse, HttpResponse
        from .models import CompanySettings
        logo = CompanySettings.load().logo
        if not logo:
            return Response(status=404)
        if settings.USE_X_ACCEL_REDIRECT:
            resp = HttpResponse()
            resp['X-Accel-Redirect'] = f'/protected-media/{logo.name}'
            resp['Content-Type'] = ''
            return resp
        return FileResponse(logo.open('rb'))
