from datetime import timedelta

from django.db import transaction
from django.db.models import Case, Count, DateField, F, IntegerField, Prefetch, Q, Sum, When
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from core.audit import AuditLog, AuditMixin, audited_update, diff, record, snapshot
from core.csvio import CSVExportMixin, CSVImportMixin
from core.models import CompanySettings
from core.permissions import CatalogPermission, FinancePermission, SalesPermission
from core.scoping import check_branch_write, scope_sales
from crmapp.models import Account, Contact
from notifications.models import Notification
from notifications.service import notify

from .models import (Campaign, CreditNote, Deal, Invoice, InvoiceLine, Lead, Payment, Quote, Refund,
                     Service)
from .pdf import render_document
from .services import buyer_block, issue_credit_note, record_payment, record_refund, seller_block
from .serializers import (CampaignSerializer, CreditNoteSerializer, DealSerializer, InvoiceSerializer,
                          LeadConvertSerializer, LeadSerializer, PaymentSerializer, QuoteSerializer, RefundSerializer,
                          ServiceSerializer)


class CampaignViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [SalesPermission]
    serializer_class = CampaignSerializer
    search_fields = ['name']
    filterset_fields = ['channel', 'is_active']
    ordering = ['-created_at']

    def get_queryset(self):
        return Campaign.objects.annotate(
            leads_count=Count('leads', distinct=True),
            won_count=Count('deals', filter=Q(deals__stage='WON'), distinct=True))


class ServiceViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [CatalogPermission]
    serializer_class = ServiceSerializer
    queryset = Service.objects.all()
    search_fields = ['name', 'description']
    filterset_fields = ['branch', 'is_active']


class BranchScopedMixin:
    def perform_create(self, serializer):
        check_branch_write(self.request.user, serializer.validated_data.get('branch'))
        super().perform_create(serializer)

    def perform_update(self, serializer):
        check_branch_write(self.request.user, serializer.instance.branch)
        if 'branch' in serializer.validated_data:
            check_branch_write(self.request.user, serializer.validated_data['branch'])
        super().perform_update(serializer)

    def get_create_kwargs(self):
        data = {'created_by': self.request.user}
        return data


class LeadViewSet(BranchScopedMixin, AuditMixin, CSVExportMixin, CSVImportMixin, viewsets.ModelViewSet):
    permission_classes = [SalesPermission]
    serializer_class = LeadSerializer
    search_fields = ['name', 'company', 'phone', 'email', 'handle', 'notes']
    filterset_fields = {'status': ['exact', 'in'], 'source': ['exact'], 'campaign': ['exact'],
                        'branch': ['exact'], 'owner': ['exact'], 'created_at': ['gte', 'lte']}
    ordering_fields = ['created_at', 'next_follow_up', 'name']
    csv_fields = ['id', 'name', 'company', 'phone', 'email', 'handle', 'source', 'branch', 'status', 'notes',
                  'created_at']

    def get_queryset(self):
        qs = Lead.objects.select_related('owner', 'campaign', 'interest').prefetch_related(
            Prefetch('deals', queryset=Deal.objects.only('id', 'lead_id')))
        return scope_sales(qs, self.request.user)

    def get_create_kwargs(self):
        kw = super().get_create_kwargs()
        if 'owner' not in self.request.data:
            kw['owner'] = self.request.user
        return kw

    def after_save(self, instance, created, before):
        if created and instance.owner_id != self.request.user.pk:
            notify(instance.owner, f'New lead assigned: {instance.name}', instance.notes,
                   Notification.Kind.ASSIGNED, f'/leads/{instance.pk}')
        elif before and before.get('owner') != instance.owner_id:
            notify(instance.owner, f'Lead reassigned to you: {instance.name}', '', Notification.Kind.ASSIGNED,
                   f'/leads/{instance.pk}')

    @extend_schema(description='Body: fields of the account/contact/deal to create (all optional; defaults come from the lead). Creates account + contact + deal and marks the lead CONVERTED.')
    @action(detail=True, methods=['post'])
    def convert(self, request, pk=None):
        """Turn a lead into an account + contact + deal in one step."""
        lead = self.get_object()
        check_branch_write(request.user, lead.branch)
        if lead.status == Lead.Status.CONVERTED:
            return Response({'detail': 'This lead is already converted.'}, status=400)
        s = LeadConvertSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        with transaction.atomic():
            account = None
            if d.get('account_id'):
                account = get_object_or_404(Account, pk=d['account_id'])
            else:
                account = Account.objects.create(name=lead.company or lead.name, email=lead.email or None,
                                                 phone=lead.phone or None, owner=lead.owner,
                                                 createdBy=request.user)
                record(request.user, AuditLog.Action.CREATE, account, snapshot(account))
            first, _, last = lead.name.partition(' ')
            contact = Contact.objects.create(first_name=first, last_name=last, email=lead.email, phone=lead.phone,
                                             instagram=lead.handle, account=account, owner=lead.owner,
                                             createdBy=request.user)
            record(request.user, AuditLog.Action.CREATE, contact, snapshot(contact))
            value = d.get('value')
            if value is None:
                value = lead.interest.unit_price if lead.interest_id else 0
            deal = Deal.objects.create(
                title=d.get('deal_title') or f'{lead.interest.name if lead.interest_id else "Project"} — {account.name}',
                account=account, contact=contact, lead=lead, campaign=lead.campaign, source=lead.source,
                branch=lead.branch, owner=lead.owner, value=value, stage=Deal.Stage.CONTACTED,
                expected_close=d.get('expected_close'), created_by=request.user)
            record(request.user, AuditLog.Action.CREATE, deal, snapshot(deal))
            before = snapshot(lead)
            lead.status = Lead.Status.CONVERTED
            lead.account = account
            lead.contact = contact
            lead.save()
            record(request.user, AuditLog.Action.UPDATE, lead, {'status': [before['status'], lead.status]})
        return Response(DealSerializer(deal, context={'request': request}).data, status=201)


class DealViewSet(BranchScopedMixin, AuditMixin, CSVExportMixin, viewsets.ModelViewSet):
    permission_classes = [SalesPermission]
    serializer_class = DealSerializer
    search_fields = ['title', 'account__name', 'notes']
    filterset_fields = {'stage': ['exact', 'in'], 'branch': ['exact'], 'owner': ['exact'], 'account': ['exact'],
                        'campaign': ['exact'], 'expected_close': ['gte', 'lte'], 'closed_at': ['gte', 'lte']}
    ordering_fields = ['created_at', 'value', 'expected_close', 'position']
    csv_fields = ['id', 'title', 'account', 'branch', 'stage', 'value', 'expected_close', 'lost_reason',
                  'created_at', 'closed_at']

    def get_queryset(self):
        qs = Deal.objects.select_related('owner', 'account', 'contact', 'campaign', 'project')
        return scope_sales(qs, self.request.user)

    def get_create_kwargs(self):
        kw = super().get_create_kwargs()
        if 'owner' not in self.request.data:
            kw['owner'] = self.request.user
        return kw

    def after_save(self, instance, created, before):
        if instance.stage == Deal.Stage.WON and (created or (before and before.get('stage') != Deal.Stage.WON)):
            self._on_won(instance)
        if not created and before and before.get('owner') != instance.owner_id:
            notify(instance.owner, f'Deal assigned to you: {instance.title}', '', Notification.Kind.ASSIGNED,
                   f'/deals/{instance.pk}')

    def _on_won(self, deal):
        from delivery.models import Project
        if not Project.objects.filter(deal=deal).exists():
            project = Project.objects.create(name=deal.title, account=deal.account, deal=deal, branch=deal.branch,
                                             owner=deal.owner, status=Project.Status.PLANNED, budget=deal.value,
                                             created_by=self.request.user)
            record(self.request.user, AuditLog.Action.CREATE, project, snapshot(project))
        notify(deal.owner, f'Deal won: {deal.title}', f'{deal.value} DA', Notification.Kind.DEAL,
               f'/deals/{deal.pk}')

    @extend_schema(description='Body: {stage, position?, lost_reason?}. Moving to WON creates the project; LOST needs lost_reason.')
    @action(detail=True, methods=['post'])
    def move(self, request, pk=None):
        """Kanban move: change stage and/or position."""
        deal = self.get_object()
        s = self.get_serializer(deal, data={k: v for k, v in request.data.items()
                                            if k in ('stage', 'position', 'lost_reason')}, partial=True)
        s.is_valid(raise_exception=True)
        self.perform_update(s)
        return Response(s.data)

    @extend_schema(description='Count and value per stage. Accepts the same filters as the deals list.')
    @action(detail=False, methods=['get'])
    def pipeline(self, request):
        """Totals per stage for the kanban header and dashboard."""
        qs = self.filter_queryset(self.get_queryset()).order_by()
        rows = qs.values('stage').annotate(count=Count('id'), value=Sum('value'))
        by_stage = {r['stage']: {'count': r['count'], 'value': str(r['value'] or 0)} for r in rows}
        out = [{'stage': s, 'label': l, **by_stage.get(s, {'count': 0, 'value': '0'})} for s, l in Deal.Stage.choices]
        return Response(out)


class PDFMixin:
    pdf_kind = 'Document'

    @action(detail=True, methods=['get'])
    def pdf(self, request, pk=None):
        doc = self.get_object()
        data = render_document(doc, self.pdf_kind)
        resp = HttpResponse(data, content_type='application/pdf')
        resp['Content-Disposition'] = f'inline; filename="{doc.number or f"draft-{doc.pk}"}.pdf"'
        return resp


class QuoteViewSet(PDFMixin, AuditMixin, viewsets.ModelViewSet):
    permission_classes = [FinancePermission]
    serializer_class = QuoteSerializer
    pdf_kind = 'Quote'
    search_fields = ['number', 'account__name', 'notes']
    filterset_fields = ['status', 'account', 'deal']

    def get_queryset(self):
        return Quote.objects.select_related('account', 'contact').prefetch_related('lines')

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    def after_save(self, instance, created, before):
        if instance.deal_id and instance.status == Quote.Status.SENT:
            deal = Deal.objects.filter(pk=instance.deal_id, stage__in=['NEW', 'CONTACTED', 'BRIEF']).first()
            if deal:
                audited_update(self.request.user, deal, stage=Deal.Stage.QUOTE_SENT)

    def perform_destroy(self, instance):
        if instance.status != Quote.Status.DRAFT:
            raise serializers.ValidationError('Only draft quotes can be deleted.')
        super().perform_destroy(instance)

    @extend_schema(description='No body. Only a SENT or ACCEPTED quote; returns the new draft invoice.')
    @action(detail=True, methods=['post'], url_path='to-invoice')
    def to_invoice(self, request, pk=None):
        self.get_object()  # permission + 404
        with transaction.atomic():
            from delivery.models import Project
            quote = Quote.objects.select_for_update().get(pk=pk)
            if quote.status not in (Quote.Status.SENT, Quote.Status.ACCEPTED):
                return Response({'detail': 'Only a sent or accepted quote can be invoiced.'}, status=400)
            existing = quote.invoices.exclude(status=Invoice.Status.VOID).first()
            if existing:
                return Response({'detail': f'This quote is already invoiced ({existing.number or "draft"}).',
                                 'invoice': existing.pk}, status=400)
            project = Project.objects.filter(deal_id=quote.deal_id).first() if quote.deal_id else None
            inv = Invoice.objects.create(account=quote.account, contact=quote.contact, deal=quote.deal, quote=quote,
                                         project=project, discount=quote.discount, tax_rate=quote.tax_rate,
                                         notes=quote.notes, created_by=request.user)
            InvoiceLine.objects.bulk_create([
                InvoiceLine(invoice=inv, service=l.service, description=l.description, quantity=l.quantity,
                            unit_price=l.unit_price, position=l.position) for l in quote.lines.all()])
            inv.recalculate()
            if quote.status != Quote.Status.ACCEPTED:
                record(request.user, AuditLog.Action.UPDATE, quote, {'status': [quote.status, 'ACCEPTED']})
                quote.status = Quote.Status.ACCEPTED
                quote.save(update_fields=['status'])
            record(request.user, AuditLog.Action.CREATE, inv, snapshot(inv))
        inv.refresh_from_db()
        return Response(InvoiceSerializer(inv, context={'request': request}).data, status=201)


@extend_schema_view(list=extend_schema(parameters=[OpenApiParameter('overdue', int, description='1 = only issued invoices past their due date')]))
class InvoiceViewSet(PDFMixin, AuditMixin, CSVExportMixin, viewsets.ModelViewSet):
    permission_classes = [FinancePermission]
    serializer_class = InvoiceSerializer
    pdf_kind = 'Invoice'
    search_fields = ['number', 'account__name', 'notes']
    filterset_fields = {'status': ['exact', 'in'], 'account': ['exact'], 'deal': ['exact'], 'project': ['exact'],
                        'issue_date': ['gte', 'lte'], 'due_date': ['lte']}
    csv_fields = ['id', 'number', 'account', 'status', 'issue_date', 'due_date', 'subtotal', 'discount', 'tax_rate',
                  'total', 'amount_credited', 'amount_paid']

    def get_queryset(self):
        late = Q(Invoice.overdue_q())
        qs = Invoice.objects.select_related('account', 'contact', 'project').prefetch_related(
            'lines', 'credit_notes',
            Prefetch('payments', queryset=Payment.objects.select_related('money_account', 'invoice')),
            Prefetch('refunds', queryset=Refund.objects.select_related('money_account', 'invoice')))
        if self.request.query_params.get('overdue') in ('1', 'true'):
            qs = qs.filter(late)
        # Overdue invoices come first, the most overdue at the top; everything else keeps the usual order.
        return qs.annotate(
            is_late=Case(When(late, then=1), default=0, output_field=IntegerField()),
            late_since=Case(When(late, then=F('due_date')), default=None, output_field=DateField()),
        ).order_by('-is_late', 'late_since', '-issue_date', '-id')

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    def perform_destroy(self, instance):
        if instance.status != Invoice.Status.DRAFT:
            raise serializers.ValidationError('Only draft invoices can be deleted; void it instead.')
        super().perform_destroy(instance)

    @extend_schema(description='No body. Only a DRAFT with at least one line and a total above zero; assigns the number.')
    @action(detail=True, methods=['post'])
    def issue(self, request, pk=None):
        self.get_object()
        with transaction.atomic():
            inv = Invoice.objects.select_for_update().get(pk=pk)
            if inv.status != Invoice.Status.DRAFT:
                return Response({'detail': 'Only a draft invoice can be issued.'}, status=400)
            if not inv.lines.exists() or inv.total <= 0:
                return Response({'detail': 'An invoice needs at least one line and a total above zero.'},
                                status=400)
            # The date and number are fixed now, so the series stays in date order (audit B4-05).
            before = snapshot(inv)
            inv.status = Invoice.Status.ISSUED
            inv.issue_date = timezone.localdate()
            if not inv.due_date or inv.due_date < inv.issue_date:
                inv.due_date = inv.issue_date + timedelta(days=CompanySettings.load().payment_terms_days)
            inv.seller = seller_block(CompanySettings.load())
            inv.buyer = buyer_block(inv.account)
            inv.save(update_fields=['status', 'issue_date', 'due_date', 'number', 'seller', 'buyer'])
            record(request.user, AuditLog.Action.UPDATE, inv, diff(before, snapshot(inv)))
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(description='Body: {reason} (required). Drafts are deleted instead.')
    @action(detail=True, methods=['post'])
    def void(self, request, pk=None):
        self.get_object()
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            return Response({'reason': 'A reason is required.'}, status=400)
        with transaction.atomic():
            inv = Invoice.objects.select_for_update().get(pk=pk)
            if inv.status == Invoice.Status.DRAFT:
                return Response({'detail': 'Delete the draft instead of voiding it.'}, status=400)
            if inv.status == Invoice.Status.VOID:
                return Response({'detail': 'Already void.'}, status=400)
            if inv.payments.filter(voided=False).exists():
                return Response({'detail': 'Void its payments first.'}, status=400)
            if inv.credit_notes.filter(status=CreditNote.Status.ISSUED).exists():
                return Response({'detail': 'This invoice has credit notes; credit the rest instead of voiding.'},
                                status=400)
            before = inv.status
            inv.status = Invoice.Status.VOID
            inv.save(update_fields=['status'])
            record(request.user, AuditLog.Action.VOID, inv, {'status': [before, inv.status], 'reason': reason})
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)


class PaymentViewSet(AuditMixin, viewsets.ModelViewSet):
    permission_classes = [FinancePermission]
    serializer_class = PaymentSerializer
    filterset_fields = {'invoice': ['exact'], 'money_account': ['exact'], 'date': ['gte', 'lte'],
                        'voided': ['exact']}
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        return Payment.objects.select_related('invoice', 'money_account')

    def perform_create(self, serializer):
        record_payment(serializer, self.request.user)

    @extend_schema(description='Body: {reason} (required). Reverses the linked income transaction.')
    @action(detail=True, methods=['post'])
    def void(self, request, pk=None):
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            return Response({'reason': 'A reason is required.'}, status=400)
        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(pk=self.get_object().pk)
            if payment.voided:
                return Response({'detail': 'Already void.'}, status=400)
            inv = Invoice.objects.select_for_update(of=('self',)).get(pk=payment.invoice_id)
            other = inv.payments.filter(voided=False).exclude(pk=payment.pk).aggregate(s=Sum('amount'))['s'] or 0
            refunded = inv.refunds.filter(voided=False).aggregate(s=Sum('amount'))['s'] or 0
            if other < refunded:
                return Response({'detail': 'Part of this payment was refunded to the client; it cannot be voided.'},
                                status=400)
            payment.voided = True
            payment.void_reason = reason
            payment.save(update_fields=['voided', 'void_reason'])
            from finance.models import Transaction
            for tx in Transaction.objects.filter(payment=payment, voided=False):
                audited_update(request.user, tx, voided=True, void_reason=reason)
            payment.invoice.refresh_payment_status()
            record(request.user, AuditLog.Action.VOID, payment, {'reason': reason})
        return Response(self.get_serializer(payment).data)


class CreditNoteViewSet(PDFMixin, AuditMixin, viewsets.ModelViewSet):
    permission_classes = [FinancePermission]
    serializer_class = CreditNoteSerializer
    pdf_kind = 'Credit note'
    search_fields = ['number', 'account__name', 'reason']
    filterset_fields = ['status', 'invoice', 'account']

    def get_queryset(self):
        return CreditNote.objects.select_related('account', 'contact', 'invoice').prefetch_related('lines')

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    def perform_destroy(self, instance):
        if instance.status != CreditNote.Status.DRAFT:
            raise serializers.ValidationError('An issued credit note is kept for the records.')
        super().perform_destroy(instance)

    @extend_schema(description='No body. Issues a draft credit note.')
    @action(detail=True, methods=['post'])
    def issue(self, request, pk=None):
        issue_credit_note(self.get_object(), request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)


class RefundViewSet(viewsets.ModelViewSet):
    """Refunds are created and read; to undo one, record a payment (money moved twice is visible)."""
    permission_classes = [FinancePermission]
    serializer_class = RefundSerializer
    filterset_fields = ['invoice', 'credit_note', 'money_account']
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        return Refund.objects.select_related('invoice', 'money_account')

    def perform_create(self, serializer):
        record_refund(serializer, self.request.user)
