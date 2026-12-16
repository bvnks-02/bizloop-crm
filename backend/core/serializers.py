from django.contrib.auth import get_user_model, password_validation
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import AuditLog, Profile, Role
from .roles import has_role, is_ceo, role_of

User = get_user_model()


class LoginSerializer(TokenObtainPairSerializer):
    """Accepts a username or an email address in the `username` field."""

    def validate(self, attrs):
        login = attrs.get(self.username_field, '')
        if '@' in login:
            # Only an unambiguous email maps to a username (audit B2-09); otherwise the login fails as unknown.
            matches = list(User.objects.filter(email__iexact=login).values_list('username', flat=True)[:2])
            if len(matches) == 1:
                attrs[self.username_field] = matches[0]
        return super().validate(attrs)

    @classmethod
    def get_token(cls, user):
        from .authentication import stamp
        return stamp(super().get_token(user), user)


def validate_unique_email(value, instance=None):
    """Emails are unique, case-insensitive (audit B2-09)."""
    value = (value or '').strip()
    if value:
        qs = User.objects.filter(email__iexact=value)
        if instance is not None:
            qs = qs.exclude(pk=instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Another team member already uses this email.')
    return value


class RoleFieldsMixin:
    """Drop fields the requesting user may not read or write (audit 0.7). Override `restricted_fields`."""

    def restricted_fields(self, user):
        return set()

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request is not None:
            for name in self.restricted_fields(request.user):
                fields.pop(name, None)
        return fields


class UserMiniSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'name']

    def get_name(self, obj):
        return obj.get_full_name() or obj.username


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = ['role', 'branch', 'job_title', 'phone', 'skills', 'employee_id', 'default_commission_rate',
                  'language', 'dark_mode', 'notify_telegram', 'telegram_linked', 'must_change_password',
                  'email_signature']
        read_only_fields = ['telegram_linked', 'must_change_password']

    telegram_linked = serializers.SerializerMethodField()

    def get_telegram_linked(self, obj):
        return bool(obj.telegram_chat_id)


class ManagedProfileSerializer(RoleFieldsMixin, ProfileSerializer):
    """Profile as seen by CEO/HR managing people: commission rates are finance data (audit B2-03)."""

    def restricted_fields(self, user):
        from .roles import FINANCE_ROLES
        return set() if has_role(user, FINANCE_ROLES) else {'default_commission_rate'}


class DirectoryProfileSerializer(ProfileSerializer):
    class Meta(ProfileSerializer.Meta):
        fields = ['role', 'branch', 'job_title', 'skills', 'telegram_linked']


class DirectoryUserSerializer(serializers.ModelSerializer):
    """Team directory for everyone who does not manage people: no contact details, no pay (audit B2-03)."""
    profile = DirectoryProfileSerializer(read_only=True)
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'name', 'first_name', 'last_name', 'is_active', 'profile']
        read_only_fields = fields

    def get_name(self, obj):
        return obj.get_full_name() or obj.username


class UserSerializer(serializers.ModelSerializer):
    profile = ManagedProfileSerializer()
    name = serializers.SerializerMethodField()
    password = serializers.CharField(write_only=True, required=False, allow_blank=False)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'name', 'is_active', 'date_joined',
                  'last_login', 'profile', 'password']
        read_only_fields = ['date_joined', 'last_login']

    def get_name(self, obj):
        return obj.get_full_name() or obj.username

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    def validate_email(self, value):
        return validate_unique_email(value, self.instance)

    def validate(self, attrs):
        request = self.context['request']
        profile = attrs.get('profile') or {}
        if not is_ceo(request.user):
            # Other roles never change roles, commission rates or account status (CEO and HR can).
            for f in ('role', 'default_commission_rate'):
                if f in profile:
                    raise serializers.ValidationError({'profile': {f: 'Only the CEO can change this.'}})
            if 'is_active' in attrs or 'password' in attrs or 'username' in attrs:
                raise serializers.ValidationError('Only the CEO can change login details.')
        if self.instance is None and not attrs.get('password'):
            raise serializers.ValidationError({'password': 'A starting password is required.'})
        return attrs

    @transaction.atomic
    def create(self, validated):
        profile = validated.pop('profile', {})
        password = validated.pop('password')
        user = User(**validated)
        user.set_password(password)
        user.save()
        # The CEO chose this password, so the person must pick their own at first sign-in (audit B2-04).
        Profile.objects.filter(user=user).update(**profile, must_change_password=True)
        user.refresh_from_db()
        return user

    @transaction.atomic
    def update(self, instance, validated):
        profile = validated.pop('profile', None)
        password = validated.pop('password', None)
        was_active = instance.is_active
        for k, v in validated.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        if profile:
            p = instance.profile
            for k, v in profile.items():
                setattr(p, k, v)
            p.save()
        if password or (was_active and not instance.is_active):
            # A reset password or a deactivation ends every open session of that person (audit B1-04).
            from .authentication import end_sessions
            end_sessions(instance)
            if password:
                Profile.objects.filter(user=instance).update(must_change_password=True)
            instance.profile.refresh_from_db()
        return instance


class MeSerializer(serializers.ModelSerializer):
    profile = ProfileSerializer()
    name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    telegram_link = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'name', 'date_joined', 'role',
                  'profile', 'permissions', 'telegram_link']
        read_only_fields = ['username', 'date_joined']

    def get_name(self, obj):
        return obj.get_full_name() or obj.username

    def get_role(self, obj):
        return role_of(obj)

    def get_permissions(self, obj):
        from .roles import (CRM_WRITE_ROLES, DELIVERY_GLOBAL_ROLES, DELIVERY_MANAGE_ROLES, FINANCE_ROLES,
                            PAYOUT_APPROVER_ROLES, SALES_READ_ROLES, SALES_ROLES, head_branch_of)
        r = role_of(obj)
        return {
            'finance': r in FINANCE_ROLES,
            'sales': r in SALES_READ_ROLES,
            'sales_write': r in (SALES_READ_ROLES - {Role.COO}),
            'crm_write': r in CRM_WRITE_ROLES,
            'billing': r in SALES_ROLES,
            'delivery_all': r in DELIVERY_GLOBAL_ROLES,
            'delivery_manage': r in DELIVERY_MANAGE_ROLES or head_branch_of(obj) is not None,
            'people_manage': is_ceo(obj),
            'audit': is_ceo(obj),
            'approve_payouts': has_role(obj, PAYOUT_APPROVER_ROLES),
            'ceo': is_ceo(obj),
            'head_branch': head_branch_of(obj),
        }

    def validate_email(self, value):
        return validate_unique_email(value, self.instance)

    def get_telegram_link(self, obj):
        from django.conf import settings
        if not settings.TELEGRAM_BOT_USERNAME:
            return None
        return f'https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={obj.profile.telegram_link_code}'

    def update(self, instance, validated):
        profile = validated.pop('profile', None) or {}
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        allowed = {'job_title', 'phone', 'skills', 'language', 'dark_mode', 'notify_telegram', 'email_signature'}
        p = instance.profile
        for k, v in profile.items():
            if k in allowed:
                setattr(p, k, v)
        p.save()
        return instance


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField()

    def validate_current_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('Current password is incorrect.')
        return value

    def validate_new_password(self, value):
        password_validation.validate_password(value, self.context['request'].user)
        return value


class AuditLogSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)

    class Meta:
        model = AuditLog
        fields = ['id', 'actor', 'action', 'model', 'object_id', 'object_repr', 'changes', 'created_at']


class CompanySettingsSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()

    class Meta:
        from .models import CompanySettings
        model = CompanySettings
        exclude = ['id']
        read_only_fields = ['updated_at']
        extra_kwargs = {'logo': {'write_only': True}}

    def get_logo_url(self, obj) -> str | None:
        return f'/api/company/logo/?v={int(obj.updated_at.timestamp())}' if obj.logo else None

    def validate_logo(self, value):
        if value and value.size > 1024 * 1024:
            raise serializers.ValidationError('The logo must be smaller than 1 MB.')
        if value and getattr(value, 'image', None) is not None and value.image.format not in ('PNG', 'JPEG'):
            raise serializers.ValidationError('Use a PNG or JPEG logo.')
        return value

    def validate_default_tax_rate(self, value):
        if not 0 <= value <= 100:
            raise serializers.ValidationError('Between 0 and 100.')
        return value

    def validate(self, attrs):
        import re
        names = ['invoice_prefix', 'quote_prefix', 'credit_note_prefix']
        values = {n: attrs.get(n, getattr(self.instance, n, '')) for n in names}
        for n in names:
            if n in attrs and not re.fullmatch(r'[A-Z]{1,6}', attrs[n]):
                raise serializers.ValidationError({n: 'Use 1 to 6 capital letters.'})
        if len(set(values.values())) < len(names):
            raise serializers.ValidationError({'invoice_prefix': 'Each document series needs its own prefix.'})
        return attrs


class AccessTokenSerializer(serializers.ModelSerializer):
    """A personal access token without its secret. `days` (default 90, null = never) only on create."""

    days = serializers.IntegerField(write_only=True, required=False, allow_null=True, min_value=1, max_value=3650)
    user_name = serializers.SerializerMethodField()

    class Meta:
        from .models import PersonalAccessToken
        model = PersonalAccessToken
        fields = ['id', 'user', 'user_name', 'name', 'prefix', 'scope', 'days', 'expires_at', 'last_used_at',
                  'revoked_at', 'created_at']
        read_only_fields = ['id', 'user', 'prefix', 'expires_at', 'last_used_at', 'revoked_at', 'created_at']

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username
