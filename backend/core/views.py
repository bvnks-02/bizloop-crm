from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import generics, mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .audit import AuditMixin, record, snapshot
from .models import AuditLog, Role
from .permissions import CEOOnly, RolePermission
from .roles import has_role, is_ceo
from .serializers import (AuditLogSerializer, ChangePasswordSerializer, DirectoryUserSerializer, LoginSerializer,
                          MeSerializer, UserMiniSerializer, UserSerializer)

User = get_user_model()


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'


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
        request.user.set_password(s.validated_data['new_password'])
        request.user.save()
        record(request.user, AuditLog.Action.UPDATE, request.user, {'password': 'changed'})
        return Response(status=status.HTTP_204_NO_CONTENT)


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
        instance.is_active = False
        instance.save(update_fields=['is_active'])
        record(self.request.user, AuditLog.Action.UPDATE, instance, {'is_active': [True, False]})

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


class HealthView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        from django.db import connection
        with connection.cursor() as c:
            c.execute('SELECT 1')
        return Response({'status': 'ok'})
