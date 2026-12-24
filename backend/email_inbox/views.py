from email.utils import parseaddr
from urllib.parse import quote

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from svix.webhooks import Webhook, WebhookVerificationError

from core.audit import AuditMixin
from core.roles import FULL_ACCESS_ROLES, role_of
from notifications.models import Notification
from notifications.service import notify

from . import rendering, services
from .matching import match_contact_account
from .models import EmailAddress, EmailAttachment, EmailMessage, EmailTemplate, EmailThread, normalize_subject
from .permissions import (EmailAddressPermission, EmailPermission, EmailTemplatePermission, scope_email_threads,
                          visible_addresses)
from .serializers import (BulkFlagsSerializer, ComposeSerializer, EmailAddressSerializer, EmailMessageSerializer,
                          EmailTemplateSerializer, EmailThreadSerializer, FlagsSerializer, ForwardSerializer,
                          ReplySerializer)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
Folder = EmailThread.Folder
OUT = EmailMessage.Direction.OUT
IN = EmailMessage.Direction.IN


def with_signature(body, user):
    signature = (getattr(getattr(user, 'profile', None), 'email_signature', '') or '').strip()
    if not signature:
        return body
    # "-- " (dash dash space) is the standard delimiter mail clients use to fold signatures.
    return f'{body.rstrip()}\n\n-- \n{signature}'


class SendFailed(Exception):
    pass


def send(**kwargs):
    """services.send_email in the Bizloop template, with Resend's refusal turned into a message the person can act on."""
    kwargs['html'] = kwargs.get('html') or rendering.render(kwargs['text'])
    try:
        return services.send_email(**kwargs)
    except requests.HTTPError as e:
        try:
            reason = e.response.json().get('message') or e.response.reason
        except ValueError:
            reason = e.response.reason
        raise SendFailed(f'The email was not sent: {reason}') from e
    except requests.RequestException as e:
        raise SendFailed('The email was not sent: the mail service could not be reached. Try again.') from e


def uploaded_files(request):
    """(filename, bytes) for each file in the `attachments` multipart field, or a 400 Response when too large."""
    files = request.FILES.getlist('attachments') if hasattr(request, 'FILES') else []
    if sum(f.size for f in files) > MAX_UPLOAD_BYTES:
        return Response({'attachments': ['Attachments are limited to 25 MB in total.']}, status=400)
    return [(f.name, f.read()) for f in files]


def store_message(*, thread, direction, from_address, to, subject, body, cc=(), bcc=(), from_name='', body_html='',
                  files=(), user=None, resend_id='', message_id='', in_reply_to=''):
    message = EmailMessage.objects.create(
        thread=thread, direction=direction, from_address=from_address, from_name=from_name[:200],
        to_addresses=list(to), cc_addresses=list(cc), bcc_addresses=list(bcc), subject=subject[:255], body=body,
        body_html=body_html, resend_message_id=resend_id, message_id_header=message_id[:255],
        in_reply_to_header=in_reply_to[:255], sent_by=user)
    for name, data in files:
        att = EmailAttachment(message=message, filename=name[:255], size=len(data),
                              content_type=_guess_type(name))
        att.file.save(name, ContentFile(data), save=True)
    return message


def deliver(*, user, address, to, subject, body, html=None, cc=(), bcc=(), files=(), headers=None, contact=None, account=None):
    """Send a new email and store its conversation. Returns (thread, message)."""
    result = send(from_address=address.address, to=to, cc=cc, bcc=bcc, subject=subject, text=body, html=html,
                  headers=headers, attachments=files)
    if not contact and not account:
        contact, account = match_contact_account(to[0])
    with transaction.atomic():
        thread = EmailThread.objects.create(address=address, subject=subject, last_message_at=timezone.now(),
                                            contact=contact, account=account)
        message = store_message(thread=thread, direction=OUT, from_address=address.address, to=to, cc=cc, bcc=bcc,
                                subject=subject, body=body, files=files, user=user, resend_id=result.get('id', ''))
    return thread, message


def _guess_type(name):
    import mimetypes
    return mimetypes.guess_type(name)[0] or 'application/octet-stream'


def private_file(fieldfile, filename):
    """Serve a stored file to an already-authorized user. Always a download, never rendered on our origin."""
    if settings.USE_X_ACCEL_REDIRECT:
        resp = HttpResponse()
        resp['X-Accel-Redirect'] = quote(f'/protected-media/{fieldfile.name}')
        resp['Content-Type'] = ''
    else:
        resp = FileResponse(fieldfile.open('rb'))
    resp['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote(filename)}"
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp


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


BOXES = {
    'inbox': Q(folder=Folder.INBOX),
    'unread': Q(folder=Folder.INBOX, is_read=False),
    'starred': Q(is_starred=True) & ~Q(folder=Folder.TRASH),
    'sent': Q(messages__direction=OUT) & ~Q(folder=Folder.TRASH),
    'archive': Q(folder=Folder.ARCHIVE),
    'trash': Q(folder=Folder.TRASH),
}


class EmailThreadViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = EmailThreadSerializer

    def handle_exception(self, exc):
        if isinstance(exc, SendFailed):
            return Response({'detail': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        return super().handle_exception(exc)

    permission_classes = [EmailPermission]
    filterset_fields = ['address', 'is_read', 'is_starred', 'folder', 'contact', 'account']
    search_fields = ['subject', 'messages__body', 'messages__from_address', 'messages__from_name',
                     'contact__first_name', 'contact__last_name', 'account__name']

    def scoped(self):
        return scope_email_threads(EmailThread.objects.all(), self.request.user)

    def get_queryset(self):
        qs = self.scoped().select_related('address', 'contact', 'account').prefetch_related('messages__attachments')
        box = self.request.query_params.get('box')
        if box in BOXES:
            qs = qs.filter(BOXES[box]).distinct()
        return qs

    @action(detail=False, methods=['get'])
    def counts(self, request):
        qs = self.scoped()
        agg = qs.aggregate(
            inbox=Count('id', filter=Q(folder=Folder.INBOX)),
            unread=Count('id', filter=Q(folder=Folder.INBOX, is_read=False)),
            starred=Count('id', filter=Q(is_starred=True) & ~Q(folder=Folder.TRASH)),
            archive=Count('id', filter=Q(folder=Folder.ARCHIVE)),
            trash=Count('id', filter=Q(folder=Folder.TRASH)),
        )
        agg['sent'] = qs.filter(BOXES['sent']).distinct().count()
        return Response(agg)

    @action(detail=True, methods=['get'])
    def messages(self, request, pk=None):
        thread = self.get_object()
        if not thread.is_read:
            thread.is_read = True
            thread.save(update_fields=['is_read'])
        msgs = thread.messages.select_related('sent_by').prefetch_related('attachments').order_by('created_at')
        return Response(EmailMessageSerializer(msgs, many=True).data)

    @action(detail=True, methods=['post'])
    def flags(self, request, pk=None):
        thread = self.get_object()
        s = FlagsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        for k, v in s.validated_data.items():
            setattr(thread, k, v)
        thread.save(update_fields=list(s.validated_data) or None)
        return Response(EmailThreadSerializer(self.get_queryset().get(pk=thread.pk)).data)

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        s = BulkFlagsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        changes = {k: v for k, v in s.validated_data.items() if k != 'ids'}
        if not changes:
            return Response({'detail': 'Nothing to change.'}, status=400)
        n = self.scoped().filter(pk__in=s.validated_data['ids']).update(**changes)
        return Response({'updated': n})

    @action(detail=True, methods=['delete'], url_path='delete-forever')
    def delete_forever(self, request, pk=None):
        thread = self.get_object()
        if thread.folder != Folder.TRASH:
            return Response({'detail': 'Move the conversation to Trash first.'}, status=400)
        for att in EmailAttachment.objects.filter(message__thread=thread):
            att.file.delete(save=False)
        thread.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['post'])
    def compose(self, request):
        s = ComposeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        address = data['address']
        if address not in visible_addresses(request.user):
            return Response({'detail': 'You cannot send from this address.'}, status=status.HTTP_403_FORBIDDEN)
        files = uploaded_files(request)
        if isinstance(files, Response):
            return files

        body = with_signature(data['body'], request.user)
        result = send(from_address=address.address, to=data['to'], cc=data['cc'], bcc=data['bcc'],
                                     subject=data['subject'], text=body, attachments=files)
        contact, account = data.get('contact'), data.get('account')
        if not contact and not account:
            c, a = match_contact_account(data['to'][0])
            contact, account = (c.id if c else None), (a.id if a else None)
        with transaction.atomic():
            thread = EmailThread.objects.create(address=address, subject=data['subject'], last_message_at=timezone.now(),
                                                contact_id=contact, account_id=account)
            message = store_message(thread=thread, direction=OUT, from_address=address.address, to=data['to'],
                                    cc=data['cc'], bcc=data['bcc'], subject=data['subject'], body=body, files=files,
                                    user=request.user, resend_id=result.get('id', ''))
        return Response(EmailMessageSerializer(message).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def reply(self, request, pk=None):
        thread = self.get_object()
        s = ReplySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        files = uploaded_files(request)
        if isinstance(files, Response):
            return files

        own = thread.address.address
        msgs = list(thread.messages.order_by('created_at'))
        last_in = next((m for m in reversed(msgs) if m.direction == IN), None)
        if last_in:
            to = [last_in.from_address]
            cc = list(data['cc'])
            if data['reply_all']:
                for a in last_in.to_addresses + last_in.cc_addresses:
                    if a and a.lower() != own and a not in to and a not in cc:
                        cc.append(a)
        elif msgs:  # a follow-up on a conversation we started that has no answer yet
            to, cc = list(msgs[-1].to_addresses), list(data['cc']) or list(msgs[-1].cc_addresses)
        else:
            return Response({'detail': 'This conversation has no messages.'}, status=400)

        subject = thread.subject if thread.subject.lower().startswith('re:') else f'Re: {thread.subject}'.strip()
        refs = [m.message_id_header for m in msgs if m.message_id_header]
        headers = {}
        if last_in and last_in.message_id_header:
            headers['In-Reply-To'] = last_in.message_id_header
        if refs:
            headers['References'] = ' '.join(refs[-10:])
        body = with_signature(data['body'], request.user)
        result = send(from_address=own, to=to, cc=cc, bcc=data['bcc'], subject=subject, text=body,
                                     headers=headers or None, attachments=files)
        with transaction.atomic():
            message = store_message(thread=thread, direction=OUT, from_address=own, to=to, cc=cc, bcc=data['bcc'],
                                    subject=subject, body=body, files=files, user=request.user,
                                    resend_id=result.get('id', ''))
            thread.last_message_at = timezone.now()
            thread.is_read = True
            thread.save(update_fields=['last_message_at', 'is_read'])
        return Response(EmailMessageSerializer(message).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def forward(self, request, pk=None):
        thread = self.get_object()
        s = ForwardSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        files = uploaded_files(request)
        if isinstance(files, Response):
            return files
        msgs = thread.messages.prefetch_related('attachments')
        original = msgs.filter(pk=data['message']).first() if data.get('message') else msgs.order_by('-created_at').first()
        if not original:
            return Response({'detail': 'Nothing to forward.'}, status=400)

        for att in original.attachments.all():
            with att.file.open('rb') as fh:
                files.append((att.filename, fh.read()))
        if sum(len(d) for _, d in files) > MAX_UPLOAD_BYTES:
            return Response({'attachments': ['Attachments are limited to 25 MB in total.']}, status=400)

        sender = f'{original.from_name} <{original.from_address}>' if original.from_name else original.from_address
        quoted = (f'---------- Forwarded message ----------\nFrom: {sender}\n'
                  f'Date: {timezone.localtime(original.created_at):%Y-%m-%d %H:%M}\nSubject: {original.subject}\n'
                  f'To: {", ".join(original.to_addresses)}\n\n{original.body}')
        body = with_signature(data['body'], request.user) + '\n\n' + quoted
        subject = original.subject if original.subject.lower().startswith('fwd:') else f'Fwd: {original.subject}'
        own = thread.address.address
        result = send(from_address=own, to=data['to'], cc=data['cc'], bcc=data['bcc'],
                                     subject=subject, text=body, attachments=files)
        with transaction.atomic():
            message = store_message(thread=thread, direction=OUT, from_address=own, to=data['to'], cc=data['cc'],
                                    bcc=data['bcc'], subject=subject, body=body, files=files, user=request.user,
                                    resend_id=result.get('id', ''))
            thread.last_message_at = timezone.now()
            thread.save(update_fields=['last_message_at'])
        return Response(EmailMessageSerializer(message).data, status=status.HTTP_201_CREATED)


class EmailAttachmentView(APIView):
    """Download one attachment, only for someone who can see its conversation."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        threads = scope_email_threads(EmailThread.objects.all(), request.user)
        att = get_object_or_404(EmailAttachment.objects.select_related('message'), pk=pk,
                                message__thread__in=threads)
        return private_file(att.file, att.filename)


def find_thread(address, sender, header_ids, subject):
    """The conversation an inbound email belongs to: by Message-ID headers, else same subject with this sender."""
    if header_ids:
        thread = EmailThread.objects.filter(address=address, messages__message_id_header__in=header_ids).first()
        if thread:
            return thread
    key = normalize_subject(subject)
    if not key:
        return None
    for thread in (EmailThread.objects.filter(address=address, subject_key=key)
                   .prefetch_related('messages').order_by('-last_message_at')[:20]):
        for m in thread.messages.all():
            if m.from_address == sender or sender in m.to_addresses or sender in m.cc_addresses:
                return thread
    return None


def website_visitor(name, address, full, headers, subject):
    """The website's contact form writes from its own address with the visitor as Reply-To. Treat the visitor as the sender,
    so the inbox shows them, replies reach them and their CRM contact is matched. Any other sender is returned unchanged."""
    if address not in settings.WEBSITE_FORM_SENDERS:
        return name, address
    reply_to = full.get('reply_to') or headers.get('reply-to') or ''
    if isinstance(reply_to, (list, tuple)):
        reply_to = reply_to[0] if reply_to else ''
    visitor_name, visitor = parseaddr(reply_to)
    try:
        validate_email(visitor)
    except ValidationError:
        return name, address
    return (visitor_name or subject.removeprefix('Site web :').strip())[:200], visitor.lower()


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
        if EmailMessage.objects.filter(direction=IN, resend_message_id=email_id).exists():
            return Response({'detail': 'duplicate'}, status=status.HTTP_200_OK)  # Resend retries deliveries

        full = services.fetch_inbound_email(email_id)
        headers = {k.lower(): v for k, v in (full.get('headers') or {}).items()}
        to_list = [a.lower() for a in (full.get('to') or [])]
        cc_list = [a.lower() for a in (full.get('cc') or [])]
        candidates = to_list + cc_list + [a.lower() for a in (full.get('received_for') or [])]
        address = None
        if candidates:
            found = {a.address.lower(): a for a in EmailAddress.objects.filter(is_active=True)}
            address = next((found[c] for c in candidates if c in found), None)
        if not address:
            return Response({'detail': 'unknown recipient'}, status=status.HTTP_200_OK)

        from_name, from_address = parseaddr(headers.get('from') or full.get('from') or '')
        from_address = (from_address or full.get('from') or '').lower()
        subject = full.get('subject') or ''
        from_name, from_address = website_visitor(from_name, from_address, full, headers, subject)
        message_id = full.get('message_id') or headers.get('message-id') or ''
        in_reply_to = headers.get('in-reply-to') or ''
        header_ids = [i for i in [in_reply_to, *str(headers.get('references') or '').split()] if i]

        files = []
        if full.get('attachments'):
            for item in services.list_inbound_attachments(email_id):
                data = services.download_attachment(item.get('download_url') or '')
                if data is not None:
                    files.append((item.get('filename') or 'attachment', data))

        contact, account = match_contact_account(from_address)
        with transaction.atomic():
            thread = find_thread(address, from_address, header_ids, subject)
            if not thread:
                thread = EmailThread.objects.create(address=address, subject=subject, contact=contact, account=account,
                                                    last_message_at=timezone.now(), is_read=False)
            else:
                thread.last_message_at = timezone.now()
                thread.is_read = False
                thread.folder = Folder.INBOX  # a new reply brings an archived or trashed conversation back
                thread.contact = thread.contact or contact
                thread.account = thread.account or account
                thread.save(update_fields=['last_message_at', 'is_read', 'folder', 'contact', 'account'])
            store_message(thread=thread, direction=IN, from_address=from_address, from_name=from_name, to=to_list,
                          cc=cc_list, subject=subject, body=full.get('text') or '', body_html=full.get('html') or '',
                          files=files, resend_id=email_id, message_id=message_id, in_reply_to=in_reply_to)

        recipients = set()
        if address.owner:
            recipients.add(address.owner)
        if address.role:
            User = get_user_model()
            recipients.update(User.objects.filter(profile__role=address.role, is_active=True))
        for recipient in recipients:
            notify(recipient, title=f'New email: {subject or "(no subject)"}', body=from_name or from_address,
                   kind=Notification.Kind.SYSTEM, link=f'/inbox/{thread.id}')

        return Response({'detail': 'ok'}, status=status.HTTP_200_OK)
