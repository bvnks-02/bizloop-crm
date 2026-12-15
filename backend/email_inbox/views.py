from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from svix.webhooks import Webhook, WebhookVerificationError

from django.db.models import Q

from core.audit import AuditMixin
from core.roles import FULL_ACCESS_ROLES, role_of
from notifications.models import Notification
from notifications.service import notify

from . import services
from .matching import match_contact_account
from .models import EmailAddress, EmailMessage, EmailTemplate, EmailThread
from .permissions import (EmailAddressPermission, EmailPermission, EmailTemplatePermission, scope_email_threads,
                          visible_addresses)
from .serializers import (ComposeSerializer, EmailAddressSerializer, EmailMessageSerializer,
                          EmailTemplateSerializer, EmailThreadSerializer, ReplySerializer)


def with_signature(body, user):
    signature = (getattr(getattr(user, 'profile', None), 'email_signature', '') or '').strip()
    if not signature:
        return body
    # "-- " (dash dash space) is the standard delimiter mail clients use to fold signatures.
    return f'{body.rstrip()}\n\n-- \n{signature}'


class EmailAddressViewSet(AuditMixin, viewsets.ModelViewSet):
    serializer_class = EmailAddressSerializer
    permission_classes = [EmailAddressPermission]
    pagination_class = None

    def get_queryset(self):
        qs = EmailAddress.objects.select_related('owner')
        r = role_of(self.request.user)
        if r in FULL_ACCESS_ROLES:
            return qs.all()
        return qs.filter(is_active=True).filter(Q(role=r) | Q(owner=self.request.user))


class EmailTemplateViewSet(AuditMixin, viewsets.ModelViewSet):
    serializer_class = EmailTemplateSerializer
    permission_classes = [EmailTemplatePermission]
    queryset = EmailTemplate.objects.select_related('created_by').all()
    pagination_class = None
    search_fields = ['name', 'subject']

    def get_create_kwargs(self):
        return {'created_by': self.request.user}


class EmailThreadViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = EmailThreadSerializer
    permission_classes = [EmailPermission]
    filterset_fields = ['address']
    search_fields = ['subject']

    def get_queryset(self):
        qs = EmailThread.objects.select_related('address', 'contact', 'account').prefetch_related('messages')
        return scope_email_threads(qs, self.request.user)

    @action(detail=True, methods=['get'])
    def messages(self, request, pk=None):
        thread = self.get_object()
        msgs = thread.messages.select_related('sent_by').order_by('created_at')
        return Response(EmailMessageSerializer(msgs, many=True).data)

    @action(detail=False, methods=['post'])
    def compose(self, request):
        serializer = ComposeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        address = data['address']
        if address not in visible_addresses(request.user):
            return Response({'detail': 'You cannot send from this address.'}, status=status.HTTP_403_FORBIDDEN)

        to = [data['to']]
        body = with_signature(data['body'], request.user)
        result = services.send_email(from_address=address.address, to=to, subject=data['subject'], text=body)
        with transaction.atomic():
            thread = EmailThread.objects.create(
                address=address, subject=data['subject'], last_message_at=timezone.now(),
                contact_id=data.get('contact'), account_id=data.get('account'))
            message = EmailMessage.objects.create(
                thread=thread, direction=EmailMessage.Direction.OUT, from_address=address.address,
                to_addresses=to, subject=data['subject'], body=body,
                resend_message_id=result.get('id', ''), sent_by=request.user)
        return Response(EmailMessageSerializer(message).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def reply(self, request, pk=None):
        thread = self.get_object()
        serializer = ReplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        body = with_signature(serializer.validated_data['body'], request.user)

        last_in = thread.messages.filter(direction=EmailMessage.Direction.IN).order_by('-created_at').first()
        to = [last_in.from_address] if last_in else []
        if not to:
            return Response({'detail': 'No inbound message to reply to on this thread.'}, status=400)

        result = services.send_email(from_address=thread.address.address, to=to,
                                      subject=f'Re: {thread.subject}'.strip(), text=body,
                                      headers={'In-Reply-To': last_in.message_id_header} if last_in.message_id_header
                                      else None)
        with transaction.atomic():
            message = EmailMessage.objects.create(
                thread=thread, direction=EmailMessage.Direction.OUT, from_address=thread.address.address,
                to_addresses=to, subject=f'Re: {thread.subject}'.strip(), body=body,
                resend_message_id=result.get('id', ''), sent_by=request.user)
            thread.last_message_at = timezone.now()
            thread.save(update_fields=['last_message_at'])
        return Response(EmailMessageSerializer(message).data, status=status.HTTP_201_CREATED)


class ResendWebhookView(APIView):
    """Receives Resend's `email.received` event. Verified by Svix signature, not auth tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        secret = settings.RESEND_WEBHOOK_SECRET
        if not secret:
            return Response({'detail': 'Webhook not configured.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            payload = Webhook(secret).verify(request.body, request.headers)
        except WebhookVerificationError:
            return Response({'detail': 'Invalid signature.'}, status=status.HTTP_401_UNAUTHORIZED)

        if payload.get('type') != 'email.received':
            return Response({'detail': 'ignored'}, status=status.HTTP_200_OK)

        event_data = payload.get('data', {})
        email_id = event_data.get('email_id') or event_data.get('id')
        if not email_id:
            return Response({'detail': 'missing email id'}, status=status.HTTP_400_BAD_REQUEST)

        full = services.fetch_inbound_email(email_id)
        to_list = full.get('to') or [event_data.get('to')]
        to_address = (to_list[0] if to_list else '').lower()
        from_address = (full.get('from') or event_data.get('from') or '').lower()
        subject = full.get('subject') or event_data.get('subject') or ''
        body = full.get('text') or full.get('html') or ''
        attachments = full.get('attachments') or []
        message_id_header = full.get('headers', {}).get('Message-ID', '')
        in_reply_to_header = full.get('headers', {}).get('In-Reply-To', '')

        address = EmailAddress.objects.filter(address__iexact=to_address, is_active=True).first()
        if not address:
            return Response({'detail': 'unknown recipient'}, status=status.HTTP_200_OK)

        contact, account = match_contact_account(from_address)

        thread = None
        if in_reply_to_header:
            thread = EmailThread.objects.filter(messages__message_id_header=in_reply_to_header).first()
        if not thread:
            thread = EmailThread.objects.filter(address=address, subject=subject).order_by('-last_message_at').first()
        if not thread:
            thread = EmailThread.objects.create(address=address, subject=subject, contact=contact, account=account,
                                                last_message_at=timezone.now())
        else:
            thread.last_message_at = timezone.now()
            if contact and not thread.contact_id:
                thread.contact = contact
            if account and not thread.account_id:
                thread.account = account
            thread.save(update_fields=['last_message_at', 'contact', 'account'])

        EmailMessage.objects.create(
            thread=thread, direction=EmailMessage.Direction.IN, from_address=from_address,
            to_addresses=to_list, subject=subject, body=body, attachments=attachments,
            resend_message_id=email_id, message_id_header=message_id_header,
            in_reply_to_header=in_reply_to_header)

        recipients = set()
        if address.owner:
            recipients.add(address.owner)
        if address.role:
            User = get_user_model()
            recipients.update(User.objects.filter(profile__role=address.role, is_active=True))
        for recipient in recipients:
            notify(recipient, title=f'New email: {subject or "(no subject)"}', body=from_address,
                  kind=Notification.Kind.SYSTEM, link=f'/inbox/{thread.id}')

        return Response({'detail': 'ok'}, status=status.HTTP_200_OK)
