import re
from html import unescape

from django.core.validators import validate_email
from rest_framework import serializers

from core.serializers import UserMiniSerializer

from .models import EmailAddress, EmailAttachment, EmailMessage, EmailTemplate, EmailThread

MAX_RECIPIENTS = 50
NON_TEXT = re.compile(r'<(script|style|head)\b.*?</\1\s*>', re.IGNORECASE | re.DOTALL)
TAG = re.compile(r'<[^>]+>')


class AddressListField(serializers.Field):
    """Accepts a list or a "a@x.com, b@y.com; c@z.com" string (what a form sends) and returns a clean list."""

    def to_internal_value(self, data):
        if data in (None, ''):
            return []
        items = data if isinstance(data, list) else str(data).replace(';', ',').split(',')
        out = []
        for item in items:
            addr = str(item).strip().lower()
            if not addr:
                continue
            try:
                validate_email(addr)
            except Exception:
                raise serializers.ValidationError(f'"{addr}" is not a valid email address.')
            if addr not in out:
                out.append(addr)
        if len(out) > MAX_RECIPIENTS:
            raise serializers.ValidationError(f'At most {MAX_RECIPIENTS} recipients.')
        return out

    def to_representation(self, value):
        return value


class EmailTemplateSerializer(serializers.ModelSerializer):
    created_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = EmailTemplate
        fields = ['id', 'name', 'subject', 'body', 'created_by', 'created_at']
        read_only_fields = ['created_by', 'created_at']


class EmailAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailAddress
        fields = ['id', 'address', 'label', 'role', 'owner', 'is_active', 'created_at']


class EmailAttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = EmailAttachment
        fields = ['id', 'filename', 'content_type', 'size', 'url']

    def get_url(self, obj):
        return f'/email/attachments/{obj.id}/'


class EmailMessageSerializer(serializers.ModelSerializer):
    sent_by = UserMiniSerializer(read_only=True)
    attachments = EmailAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = EmailMessage
        fields = ['id', 'thread', 'direction', 'from_address', 'from_name', 'to_addresses', 'cc_addresses',
                  'bcc_addresses', 'subject', 'body', 'body_html', 'attachments', 'sent_by', 'created_at']
        read_only_fields = fields


class EmailThreadSerializer(serializers.ModelSerializer):
    address_label = serializers.CharField(source='address.address', read_only=True)
    contact_name = serializers.CharField(source='contact.__str__', read_only=True, default=None)
    account_name = serializers.CharField(source='account.name', read_only=True, default=None)
    last_message = serializers.SerializerMethodField()
    message_count = serializers.SerializerMethodField()
    has_attachments = serializers.SerializerMethodField()
    participants = serializers.SerializerMethodField()

    class Meta:
        model = EmailThread
        fields = ['id', 'address', 'address_label', 'subject', 'contact', 'contact_name', 'account', 'account_name',
                  'folder', 'is_read', 'is_starred', 'last_message_at', 'last_message', 'message_count',
                  'has_attachments', 'participants', 'created_at']
        read_only_fields = fields

    # All of these read the viewset's prefetch; calling order_by()/filter() here would re-query per row.
    def _msgs(self, obj):
        return list(obj.messages.all())

    def get_last_message(self, obj):
        msgs = self._msgs(obj)
        if not msgs:
            return None
        last = msgs[-1]
        preview = last.body or ' '.join(unescape(TAG.sub(' ', NON_TEXT.sub(' ', last.body_html))).split())
        return {'direction': last.direction, 'from_address': last.from_address, 'from_name': last.from_name,
                'body': preview[:280]}

    def get_message_count(self, obj):
        return len(self._msgs(obj))

    def get_has_attachments(self, obj):
        return any(m.attachments.all() for m in self._msgs(obj))

    def get_participants(self, obj):
        names = []
        for m in self._msgs(obj):
            label = 'me' if m.direction == EmailMessage.Direction.OUT else (m.from_name or m.from_address)
            if label not in names:
                names.append(label)
        return names


class ComposeSerializer(serializers.Serializer):
    address = serializers.PrimaryKeyRelatedField(queryset=EmailAddress.objects.filter(is_active=True))
    to = AddressListField()
    cc = AddressListField(required=False, default=list)
    bcc = AddressListField(required=False, default=list)
    subject = serializers.CharField(max_length=255)
    body = serializers.CharField()
    contact = serializers.IntegerField(required=False, allow_null=True)
    account = serializers.IntegerField(required=False, allow_null=True)

    def validate_to(self, value):
        if not value:
            raise serializers.ValidationError('Add at least one recipient.')
        return value


class ReplySerializer(serializers.Serializer):
    body = serializers.CharField()
    reply_all = serializers.BooleanField(required=False, default=False)
    cc = AddressListField(required=False, default=list)
    bcc = AddressListField(required=False, default=list)


class ForwardSerializer(serializers.Serializer):
    to = AddressListField()
    cc = AddressListField(required=False, default=list)
    bcc = AddressListField(required=False, default=list)
    body = serializers.CharField(required=False, allow_blank=True, default='')
    message = serializers.IntegerField(required=False, allow_null=True)

    def validate_to(self, value):
        if not value:
            raise serializers.ValidationError('Add at least one recipient.')
        return value


class FlagsSerializer(serializers.Serializer):
    is_read = serializers.BooleanField(required=False)
    is_starred = serializers.BooleanField(required=False)
    folder = serializers.ChoiceField(choices=EmailThread.Folder.choices, required=False)


class BulkFlagsSerializer(FlagsSerializer):
    ids = serializers.ListField(child=serializers.IntegerField(), min_length=1, max_length=200)
