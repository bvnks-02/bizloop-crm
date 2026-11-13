"""JWT authentication with server-side session control (audit 1.9: B1-04, B2-04).

- Each token carries `sv`, the user's `Profile.session_version` when it was issued. A password change, a
  deactivation or "sign out everywhere" bumps the version, so the 30-minute access tokens end too, not only
  the refresh tokens. Tokens issued before 1.9 carry no `sv` and count as version 0.
- While `Profile.must_change_password` is set, only the endpoints needed to pick a new password answer.
"""
from django.db.models import F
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


def issue_tokens(user):
    """A new token pair under the current session version."""
    from rest_framework_simplejwt.tokens import RefreshToken
    refresh = stamp(RefreshToken.for_user(user), user)
    return {'refresh': str(refresh), 'access': str(refresh.access_token)}
