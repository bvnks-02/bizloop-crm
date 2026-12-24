"""The email writer: prompt + data in, one draft per person out. A person approves every email; nothing sends by itself."""
import csv
import io

from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.conf import settings
from django.db import transaction
from django.http import Http404, HttpResponse
from django.utils.decorators import method_decorator
from django.utils.html import escape
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import ALL_EXCEPT_CONTRIBUTOR, role_permission
from crmapp.models import Contact

from . import rendering, writer
from .models import DraftBatch, EmailDraft, EmailOptOut
from .permissions import visible_addresses
from .views import SendFailed, deliver, with_signature

MAX_PEOPLE = 50
EMAIL_HEADERS = {'email', 'e-mail', 'mail', 'courriel', 'adresse e-mail', 'adresse email', 'email address'}
SURE = 0.7       # the check must be at least this sure the draft follows the prompt
DOUBT = 0.3      # above this chance of an invented fact, a person looks
Status = EmailDraft.Status
OPEN = (Status.PENDING, Status.READY, Status.REVIEW, Status.SKIPPED)
WriterPermission = role_permission(read=ALL_EXCEPT_CONTRIBUTOR, write=ALL_EXCEPT_CONTRIBUTOR,
                                   delete=ALL_EXCEPT_CONTRIBUTOR, name='EmailWriter')


def parse_table(text):
    """[(email, {column: value})] from CSV, semicolon or tab separated text (what Excel copies) with a header row."""
    text = text.strip().lstrip('\ufeff')
    if not text:
        return []
    first = text.split('\n', 1)[0]
    delimiter = max('\t;,', key=first.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    header = [h.strip() for h in rows[0]]
    col = next((i for i, h in enumerate(header) if h.lower() in EMAIL_HEADERS), None)
    if col is None:
        raise serializers.ValidationError({'table': ['Add a first row with column names, one of them "email".']})
    people = []
    for n, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        address = row[col].strip().lower() if len(row) > col else ''
        try:
            validate_email(address)
        except ValidationError:
            raise serializers.ValidationError({'table': [f'Row {n}: "{address}" is not a valid email address.']})
        people.append((address, {h[:60]: c.strip()[:500] for i, (h, c) in enumerate(zip(header, row)) if i != col and h and c.strip()}))
    return people


def contact_data(c):
    """Only what an email needs. Phone, address and the email itself stay in the CRM."""
    data = {'name': c.full_name, 'job title': c.job_title, 'company': c.account.name if c.account else '',
            'status': c.status.name if c.status else '', 'notes': (c.description or '')[:500]}
    return {k: v for k, v in data.items() if v}


class EmailDraftSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailDraft
        fields = ['id', 'batch', 'to_address', 'data', 'status', 'subject', 'body', 'facts', 'flags', 'missing', 'edited', 'thread']
        read_only_fields = [f for f in fields if f not in ('subject', 'body')]


class DraftBatchSerializer(serializers.ModelSerializer):
    table = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=200_000)
    contacts = serializers.ListField(child=serializers.IntegerField(), write_only=True, required=False, max_length=MAX_PEOPLE)
    drafts = EmailDraftSerializer(many=True, read_only=True)
    from_address = serializers.CharField(source='address.address', read_only=True)
    skipped_opt_outs = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = DraftBatch
        fields = ['id', 'prompt', 'kind', 'is_prospecting', 'address', 'from_address', 'table', 'contacts', 'drafts',
                  'skipped_opt_outs', 'created_at']

    def validate_address(self, value):
        if value not in visible_addresses(self.context['request'].user):
            raise serializers.ValidationError('You cannot send from this address.')
        return value

    def create(self, validated):
        people = {}
        for address, data in parse_table(validated.pop('table', '')):
            people.setdefault(address, (data, None))
        for c in Contact.objects.filter(id__in=validated.pop('contacts', []), isActive=True).select_related('account', 'status'):
            if c.email:
                people.setdefault(c.email.lower(), (contact_data(c), c))
        total = len(people)
        if validated.get('is_prospecting'):
            for gone in EmailOptOut.objects.filter(address__in=people).values_list('address', flat=True):
                people.pop(gone)
        if not people:
            raise serializers.ValidationError({'table': ['Add at least one person with an email address.']})
        if len(people) > MAX_PEOPLE:
            raise serializers.ValidationError({'table': [f'At most {MAX_PEOPLE} people at a time.']})
        with transaction.atomic():
            batch = DraftBatch.objects.create(created_by=self.context['request'].user, **validated)
            EmailDraft.objects.bulk_create([EmailDraft(batch=batch, to_address=a, data=d, contact=c) for a, (d, c) in people.items()])
        batch.skipped_opt_outs = total - len(people)
        return batch


class DraftBatchViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.ListModelMixin,
                        mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = DraftBatchSerializer
    permission_classes = [WriterPermission]

    def get_queryset(self):
        return DraftBatch.objects.filter(created_by=self.request.user).select_related('address').prefetch_related('drafts')


def opt_out_url(address):
    return f'{settings.MAIL_PUBLIC_URL}/api/email/unsubscribe/{signing.dumps(address, salt="email-opt-out")}/'


class EmailDraftViewSet(mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = EmailDraftSerializer
    permission_classes = [WriterPermission]
    http_method_names = ['get', 'patch', 'post', 'head', 'options']

    def get_queryset(self):
        return EmailDraft.objects.filter(batch__created_by=self.request.user).select_related('batch__address', 'contact__account')

    def handle_exception(self, exc):
        if isinstance(exc, (writer.WriterError, SendFailed)):
            return Response({'detail': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        return super().handle_exception(exc)

    def closed(self, draft):
        if draft.status not in OPEN:
            return Response({'detail': 'This email was already sent.'}, status=status.HTTP_409_CONFLICT)
        return None

    def update(self, request, *args, **kwargs):
        draft = self.get_object()
        if refused := self.closed(draft):
            return refused
        s = self.get_serializer(draft, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        # A person rewrote it: the earlier check no longer describes this text, their reading replaces it.
        s.save(edited=True, status=Status.READY, flags=[], missing=[])
        return Response(s.data)

    @action(detail=True, methods=['post'])
    def write(self, request, pk=None):
        """Sort, write and check one draft. `force` writes even when the person doesn't seem concerned."""
        draft = self.get_object()
        if refused := self.closed(draft):
            return refused
        b, session = draft.batch, f'crm-writer-{draft.batch_id}'
        flags = []
        if not request.data.get('force'):
            if writer.judge(['relevant'], b.prompt, draft.data, b.kind, session)['relevant'] < DOUBT:
                draft.status, draft.flags = Status.SKIPPED, ['NOT_CONCERNED']
                draft.save(update_fields=['status', 'flags'])
                return Response(self.get_serializer(draft).data)
        out = writer.write(b.prompt, draft.data, b.kind, session)
        text = '\n'.join([out['subject'], out['body'], *(f'{k}: {v}' for k, v in out['facts'])])
        try:
            verdict = writer.judge(['invents', 'follows'], b.prompt, draft.data, b.kind, session, draft=text)
            if verdict['invents'] > DOUBT:
                flags.append('INVENTS')
            if verdict['follows'] < SURE:
                flags.append('OFF_PROMPT')
        except writer.WriterError:
            flags.append('UNCHECKED')  # no check, no "ready"
        for field, value in out.items():
            setattr(draft, field, value)
        draft.flags, draft.edited = flags, False
        draft.status = Status.REVIEW if flags or out['missing'] else Status.READY
        draft.save()
        return Response(self.get_serializer(draft).data)

    @action(detail=True, methods=['post'])
    def skip(self, request, pk=None):
        draft = self.get_object()
        if refused := self.closed(draft):
            return refused
        draft.status = Status.SKIPPED
        draft.save(update_fields=['status'])
        return Response(self.get_serializer(draft).data)

    def _render(self, draft):
        b = draft.batch
        body = with_signature(draft.body, self.request.user)
        url = opt_out_url(draft.to_address) if b.is_prospecting else ''
        return body, url, rendering.render(body, kind=b.kind, title=draft.subject, facts=draft.facts, opt_out_url=url)

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        return Response({'html': self._render(self.get_object())[2]})

    @action(detail=True, methods=['post'])
    def send(self, request, pk=None):
        draft = self.get_object()
        b = draft.batch
        if b.address not in visible_addresses(request.user):
            return Response({'detail': 'You cannot send from this address.'}, status=status.HTTP_403_FORBIDDEN)
        if not draft.subject.strip() or not draft.body.strip():
            return Response({'detail': 'This email is empty.'}, status=status.HTTP_400_BAD_REQUEST)
        if b.is_prospecting and EmailOptOut.objects.filter(address=draft.to_address).exists():
            EmailDraft.objects.filter(pk=draft.pk, status__in=OPEN).update(status=Status.SKIPPED)
            return Response({'detail': 'This person unsubscribed.'}, status=status.HTTP_409_CONFLICT)
        was = draft.status
        # Claim it first: a double click or a second tab can never send the same email twice.
        if not EmailDraft.objects.filter(pk=draft.pk, status__in=(Status.READY, Status.REVIEW)).update(status=Status.SENDING):
            return Response({'detail': 'This email was already sent.'}, status=status.HTTP_409_CONFLICT)
        body, url, html = self._render(draft)
        if draft.facts:
            head, mark, tail = body.partition(rendering.SIGNATURE_MARK)
            body = head + '\n\n' + '\n'.join(f'{k}: {v}' for k, v in draft.facts) + mark + tail
        if url:
            body += f'\n\nNe plus recevoir ces e-mails / Unsubscribe: {url}'
        headers = {'List-Unsubscribe': f'<{url}>', 'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click'} if url else None
        try:
            thread, _ = deliver(user=request.user, address=b.address, to=[draft.to_address], subject=draft.subject, body=body,
                                html=html, headers=headers, contact=draft.contact, account=getattr(draft.contact, 'account', None))
        except SendFailed:
            EmailDraft.objects.filter(pk=draft.pk).update(status=was)
            raise
        draft.status, draft.thread = Status.SENT, thread
        draft.save(update_fields=['status', 'thread'])
        return Response(self.get_serializer(draft).data)


@method_decorator(csrf_exempt, name='dispatch')  # mail apps post here without a session; the signed token is the proof
class UnsubscribeView(View):
    """The link in prospecting emails. Opening it only shows a button, because mail scanners open every link."""

    def page(self, message, button=''):
        return HttpResponse('<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                            '<title>Bizloop AI</title><body style="font:18px/1.6 Inter,Arial,sans-serif;background:#F4F4F6;color:#1F2028;margin:0;padding:12vh 24px;text-align:center">'
                            f'<p>{message}</p>{button}</body></html>')

    def get(self, request, token):
        address = get_address(token)
        return self.page(f'Ne plus recevoir nos e-mails sur <b>{escape(address)}</b> ?<br>Stop our emails to this address?',
                         '<form method="post"><button style="font:600 16px Inter,Arial;background:#7C3AED;color:#fff;border:0;border-radius:10px;padding:14px 24px">Confirmer / Confirm</button></form>')

    def post(self, request, token):
        EmailOptOut.objects.get_or_create(address=get_address(token))
        return self.page("C'est fait. Vous ne recevrez plus ces e-mails.<br>Done. You won't receive these emails again.")


def get_address(token):
    try:
        return signing.loads(token, salt='email-opt-out')
    except signing.BadSignature as e:
        raise Http404 from e
