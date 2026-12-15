from rest_framework import serializers

from core.serializers import UserMiniSerializer

from .models import EmailAddress, EmailMessage, EmailTemplate, EmailThread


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


class EmailMessageSerializer(serializers.ModelSerializer):
    sent_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = EmailMessage
        fields = ['id', 'thread', 'direction', 'from_address', 'to_addresses', 'subject', 'body', 'attachments',
                  'sent_by', 'created_at']
        read_only_fields = ['direction', 'from_address', 'to_addresses', 'resend_message_id',
                            'message_id_header', 'in_reply_to_header', 'sent_by', 'created_at']


class EmailThreadSerializer(serializers.ModelSerializer):
    address_label = serializers.CharField(source='address.address', read_only=True)
    contact_name = serializers.CharField(source='contact.__str__', read_only=True, default=None)
    account_name = serializers.CharField(source='account.name', read_only=True, default=None)
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = EmailThread
        fields = ['id', 'address', 'address_label', 'subject', 'contact', 'contact_name', 'account', 'account_name',
                  'last_message_at', 'last_message', 'created_at']

    def get_last_message(self, obj):
        # .all() reuses the viewset's prefetch (Meta ordering is created_at); order_by() would re-query per row.
        msgs = obj.messages.all()
        if not msgs:
            return None
        last = list(msgs)[-1]
        return {'direction': last.direction, 'from_address': last.from_address, 'body': last.body[:280]}


class ComposeSerializer(serializers.Serializer):
    address = serializers.PrimaryKeyRelatedField(queryset=EmailAddress.objects.filter(is_active=True))
    to = serializers.EmailField()
    subject = serializers.CharField(max_length=255)
    body = serializers.CharField()
    contact = serializers.IntegerField(required=False, allow_null=True)
    account = serializers.IntegerField(required=False, allow_null=True)


class ReplySerializer(serializers.Serializer):
    body = serializers.CharField()
