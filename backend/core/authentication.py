"""JWT authentication with server-side session control (audit 1.9: B1-04, B2-04).

- Each token carries `sv`, the user's `Profile.session_version` when it was issued. A password change, a
  deactivation or "sign out everywhere" bumps the version, so the 30-minute access tokens end too, not only
  the refresh tokens. Tokens issued before 1.9 carry no `sv` and count as version 0.
- While `Profile.must_change_password` is set, only the endpoints needed to pick a new password answer.
"""
from datetime import timedelta

from django.db.models import F
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.settings import api_settings

ALLOWED_WHILE_MUST_CHANGE = {'/api/auth/me/', '/api/auth/change-password/', '/api/auth/logout/'}
CLAIM = 'sv'


class SessionAwareJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user_id = validated_token.get(api_settings.USER_ID_CLAIM)
        if user_id is None:
            raise AuthenticationFailed('Token contained no recognizable user identification', code='token_not_valid')
        user = self.user_model.objects.select_related('profile').filter(
            **{api_settings.USER_ID_FIELD: user_id}).first()
        if user is None:
            raise AuthenticationFailed('User not found', code='user_not_found')
        if not user.is_active:
            raise AuthenticationFailed('User is inactive', code='user_inactive')
        profile = getattr(user, 'profile', None)
        if profile and int(validated_token.get(CLAIM, 0)) != profile.session_version:
            raise AuthenticationFailed('This session has ended. Sign in again.', code='session_ended')
        return user

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, _ = result
        profile = getattr(user, 'profile', None)
        if profile and profile.must_change_password and request.path not in ALLOWED_WHILE_MUST_CHANGE:
            raise PermissionDenied('Choose a new password before continuing.', code='password_change_required')
        return result


class PersonalAccessTokenAuthentication(BaseAuthentication):
    """`Authorization: Bearer bzl_...` (spec 003 §6). Other bearer values are left to the JWT class.

    It is listed first, so it also supplies the `WWW-Authenticate` header: without one DRF turns every 401 into 403,
    and the web app and the MCP only refresh their session on 401.
    """

    keyword = 'Bearer'
    LAST_USED_EVERY = timedelta(seconds=60)

    def authenticate_header(self, request):
        return 'Bearer realm="api"'

    def authenticate(self, request):
        from .models import PersonalAccessToken
        parts = get_authorization_header(request).split()
        if len(parts) != 2 or parts[0].decode().lower() != 'bearer':
            return None
        token = parts[1].decode(errors='replace')
        if not token.startswith(PersonalAccessToken.PREFIX):
            return None
        row = (PersonalAccessToken.objects.select_related('user__profile')
               .filter(token_hash=PersonalAccessToken.hash(token)).first())
        now = timezone.now()
        if row is None or row.revoked_at or (row.expires_at and row.expires_at <= now):
            raise AuthenticationFailed('This access token is unknown, revoked or expired.', code='token_not_valid')
        user = row.user
        if not user.is_active:
            raise AuthenticationFailed('User is inactive', code='user_inactive')
        profile = getattr(user, 'profile', None)
        if profile and profile.must_change_password and request.path not in ALLOWED_WHILE_MUST_CHANGE:
            raise PermissionDenied('Choose a new password before continuing.', code='password_change_required')
        if row.scope == PersonalAccessToken.Scope.READ and request.method not in ('GET', 'HEAD', 'OPTIONS'):
            raise PermissionDenied('This token is read-only.')
        if not row.last_used_at or now - row.last_used_at >= self.LAST_USED_EVERY:
            PersonalAccessToken.objects.filter(pk=row.pk).update(last_used_at=now)
        return user, row


def session_version(user):
    from .models import Profile
    return Profile.objects.filter(user=user).values_list('session_version', flat=True).first() or 0


def stamp(token, user):
    """Add the session version claim; refresh copies it into each new access token."""
    token[CLAIM] = session_version(user)
    return token


def end_sessions(user):
    """Refuse every token issued to `user` so far: blacklist refresh tokens and bump the session version."""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    from .models import Profile
    for token in OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True):
        BlacklistedToken.objects.get_or_create(token=token)
    Profile.objects.filter(user=user).update(session_version=F('session_version') + 1)
    from .models import PersonalAccessToken
    PersonalAccessToken.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())


def issue_tokens(user):
    """A new token pair under the current session version."""
    from rest_framework_simplejwt.tokens import RefreshToken
    refresh = stamp(RefreshToken.for_user(user), user)
    return {'refresh': str(refresh), 'access': str(refresh.access_token)}
