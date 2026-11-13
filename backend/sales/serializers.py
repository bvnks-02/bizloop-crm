from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from core.serializers import UserMiniSerializer

from .models import (Campaign, CreditNote, CreditNoteLine, Deal, Invoice, InvoiceLine, Lead, Payment, Quote, QuoteLine,
                     Refund, Service)
from .services import changed_fields


class CampaignSerializer(serializers.ModelSerializer):
    leads_count = serializers.IntegerField(read_only=True, default=0)
    won_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Campaign
        fields = ['id', 'name', 'channel', 'description', 'start_date', 'end_date', 'is_active', 'created_at',
                  'leads_count', 'won_count']


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ['id', 'name', 'branch', 'description', 'unit_price', 'unit', 'is_active']


class LeadSerializer(serializers.ModelSerializer):
    owner_detail = UserMiniSerializer(source='owner', read_only=True)
    campaign_name = serializers.CharField(source='campaign.name', read_only=True, default=None)
    interest_name = serializers.CharField(source='interest.name', read_only=True, default=None)
    deal_id = serializers.SerializerMethodField()

    class Meta:
        model = Lead
        fields = ['id', 'name', 'company', 'phone', 'email', 'handle', 'source', 'campaign', 'campaign_name',
                  'interest', 'interest_name', 'branch', 'status', 'owner', 'owner_detail', 'notes',
                  'disqualify_reason', 'next_follow_up', 'contact', 'account', 'deal_id', 'created_at',
                  'updated_at']
        read_only_fields = ['contact', 'account', 'created_at', 'updated_at']
        extra_kwargs = {'owner': {'required': False}}

    def get_deal_id(self, obj):
        deals = getattr(obj, '_prefetched_objects_cache', {}).get('deals')
        if deals is not None:
            return deals[0].id if deals else None
        return obj.deals.values_list('id', flat=True).first()

    def validate(self, attrs):
        if not any(attrs.get(f, getattr(self.instance, f, '')) for f in ('phone', 'email', 'handle')):
            raise serializers.ValidationError('Add a phone, email or social handle so the lead can be contacted.')
        return attrs


class LeadConvertSerializer(serializers.Serializer):
    deal_title = serializers.CharField(max_length=200, required=False)
    value = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    account_id = serializers.IntegerField(required=False)
    expected_close = serializers.DateField(required=False)


class DealSerializer(serializers.ModelSerializer):
    owner_detail = UserMiniSerializer(source='owner', read_only=True)
    account_name = serializers.CharField(source='account.name', read_only=True, default=None)
    contact_name = serializers.SerializerMethodField()
    campaign_name = serializers.CharField(source='campaign.name', read_only=True, default=None)
    probability = serializers.IntegerField(read_only=True)
    project_id = serializers.SerializerMethodField()

    class Meta:
        model = Deal
        fields = ['id', 'title', 'account', 'account_name', 'contact', 'contact_name', 'lead', 'campaign',
                  'campaign_name', 'source', 'branch', 'owner', 'owner_detail', 'value', 'stage', 'position',
                  'probability', 'expected_close', 'lost_reason', 'notes', 'closed_at', 'project_id',
                  'created_at', 'updated_at']
        read_only_fields = ['closed_at', 'created_at', 'updated_at']
        extra_kwargs = {'owner': {'required': False}}

    def get_contact_name(self, obj):
        return str(obj.contact) if obj.contact_id else None

    def get_project_id(self, obj):
        try:
            return obj.project.id
        except Exception:
            return None

    def validate(self, attrs):
        stage = attrs.get('stage', getattr(self.instance, 'stage', None))
        reason = attrs.get('lost_reason', getattr(self.instance, 'lost_reason', ''))
        if stage == Deal.Stage.LOST and not reason:
            raise serializers.ValidationError({'lost_reason': 'Say why the deal was lost.'})
        if self.instance and self.instance.stage == Deal.Stage.WON and stage != Deal.Stage.WON:
            raise serializers.ValidationError({'stage': 'A won deal cannot be reopened: its project already exists.'})
        return attrs


class LineSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False)
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all(), required=False, allow_null=True)
    description = serializers.CharField(max_length=255)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'))
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0'))
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)


class DocumentSerializer(serializers.ModelSerializer):
    lines = LineSerializer(many=True)
    account_name = serializers.CharField(source='account.name', read_only=True)
    contact_name = serializers.SerializerMethodField()
    tax_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)  # audit F5-04
    line_model = None
    line_fk = None  # name of the line's foreign key when it is not the model name

    def get_contact_name(self, obj):
        return str(obj.contact) if obj.contact_id else None

    def validate_lines(self, lines):
        if not lines:
            raise serializers.ValidationError('Add at least one line.')
        return lines

    def _save_lines(self, doc, lines):
        fk = self.line_fk or self.Meta.model._meta.model_name
        doc.lines.all().delete()
        self.line_model.objects.bulk_create([
            self.line_model(**{fk: doc}, position=i, service=l.get('service'), description=l['description'],
                            quantity=l['quantity'], unit_price=l['unit_price'])
            for i, l in enumerate(lines)])
        doc.recalculate()

    def apply_defaults(self, validated, company):
        if 'tax_rate' not in validated:
            validated['tax_rate'] = company.default_tax_rate  # audit V1-19

    @transaction.atomic
    def create(self, validated):
        from core.models import CompanySettings
        lines = validated.pop('lines')
        self.apply_defaults(validated, CompanySettings.load())
        doc = self.Meta.model.objects.create(**validated)
        self._save_lines(doc, lines)
        return doc

    @transaction.atomic
    def update(self, instance, validated):
        lines = validated.pop('lines', None)
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        if lines is not None:
            self._save_lines(instance, lines)
        else:
            instance.recalculate()
        return instance


class QuoteSerializer(DocumentSerializer):
    line_model = QuoteLine

    class Meta:
        model = Quote
        fields = ['id', 'number', 'account', 'account_name', 'contact', 'contact_name', 'deal', 'status',
                  'issue_date', 'valid_until', 'discount', 'tax_rate', 'notes', 'subtotal', 'tax_amount', 'total', 'lines',
                  'created_at']
        read_only_fields = ['number', 'subtotal', 'total', 'created_at']

    # Allowed status moves (audit B4-04). Accepting through `to-invoice` is done by the view.
    TRANSITIONS = {
        Quote.Status.DRAFT: {Quote.Status.SENT},
        Quote.Status.SENT: {Quote.Status.ACCEPTED, Quote.Status.REJECTED, Quote.Status.EXPIRED},
        Quote.Status.EXPIRED: {Quote.Status.SENT},
        Quote.Status.ACCEPTED: set(),
        Quote.Status.REJECTED: set(),
    }
    EDITABLE_AFTER_SEND = {'notes', 'valid_until', 'status'}

    def apply_defaults(self, validated, company):
        super().apply_defaults(validated, company)
        if not validated.get('valid_until') and company.quote_validity_days:
            from datetime import timedelta
            from django.utils import timezone
            start = validated.get('issue_date') or timezone.localdate()
            validated['valid_until'] = start + timedelta(days=company.quote_validity_days)

    def validate_status(self, value):
        if self.instance is None:
            if value not in (Quote.Status.DRAFT, Quote.Status.SENT):
                raise serializers.ValidationError('A new quote starts as draft or sent.')
        elif value != self.instance.status and value not in self.TRANSITIONS[self.instance.status]:
            raise serializers.ValidationError(
                f'A {self.instance.get_status_display().lower()} quote cannot become {value.lower()}.')
        return value

    def validate(self, attrs):
        if self.instance and self.instance.status != Quote.Status.DRAFT:
            locked = [f for f in changed_fields(self.instance, attrs) if f not in self.EDITABLE_AFTER_SEND]
            if locked:
                raise serializers.ValidationError(
                    {f: 'Cannot change a quote after it was sent; make a new quote.' for f in locked})
        return attrs


class PaymentSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source='invoice.number', read_only=True)
    money_account_name = serializers.CharField(source='money_account.name', read_only=True)

    class Meta:
        model = Payment
        fields = ['id', 'invoice', 'invoice_number', 'amount', 'date', 'method', 'money_account',
                  'money_account_name', 'reference', 'voided', 'void_reason', 'created_at']
        read_only_fields = ['voided', 'void_reason', 'created_at']

    def validate(self, attrs):
        invoice = attrs['invoice']
        if invoice.status == Invoice.Status.VOID:
            raise serializers.ValidationError('Cannot record a payment on a void invoice.')
        if invoice.status == Invoice.Status.DRAFT:
            raise serializers.ValidationError('Issue the invoice before recording a payment.')
        if invoice.status not in Invoice.OPEN:
            raise serializers.ValidationError('This invoice has nothing left to pay.')
        if attrs['amount'] > invoice.balance_due:
            raise serializers.ValidationError({'amount': f'More than the balance due ({invoice.balance_due} DA).'})
        return attrs


class RefundSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source='invoice.number', read_only=True)
    money_account_name = serializers.CharField(source='money_account.name', read_only=True)

    class Meta:
        model = Refund
        fields = ['id', 'invoice', 'invoice_number', 'credit_note', 'amount', 'date', 'method', 'money_account',
                  'money_account_name', 'reference', 'voided', 'created_at']
        read_only_fields = ['voided', 'created_at']


class CreditNoteMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreditNote
        fields = ['id', 'number', 'status', 'issue_date', 'reason', 'total']


class InvoiceSerializer(DocumentSerializer):
    line_model = InvoiceLine
    payments = PaymentSerializer(many=True, read_only=True)
    refunds = RefundSerializer(many=True, read_only=True)
    credit_notes = CreditNoteMiniSerializer(many=True, read_only=True)
    balance_due = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    net_total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    refundable = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    days_overdue = serializers.IntegerField(read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)

    class Meta:
        model = Invoice
        fields = ['id', 'number', 'account', 'account_name', 'contact', 'contact_name', 'deal', 'quote',
                  'project', 'project_name', 'status', 'issue_date', 'due_date', 'discount', 'tax_rate', 'notes',
                  'subtotal', 'tax_amount', 'total', 'amount_paid', 'amount_credited', 'net_total', 'balance_due', 'refundable',
                  'days_overdue', 'lines', 'payments', 'refunds', 'credit_notes', 'seller', 'buyer', 'created_at']
        # Status only moves through the issue/void actions and payments (audit B4-01).
        read_only_fields = ['number', 'status', 'subtotal', 'total', 'amount_paid', 'amount_credited', 'created_at']

    EDITABLE_AFTER_ISSUE = {'notes', 'due_date'}

    def validate(self, attrs):
        if self.instance and self.instance.status != Invoice.Status.DRAFT:
            locked = [f for f in changed_fields(self.instance, attrs) if f not in self.EDITABLE_AFTER_ISSUE]
            if locked:
                raise serializers.ValidationError(
                    {f: 'Cannot change an issued invoice; correct it with a credit note or void it.'
                     for f in locked})
        return attrs


class CreditNoteSerializer(DocumentSerializer):
    """Draft credit notes are editable; issuing goes through the `issue` action (audit B4-06)."""
    line_model = CreditNoteLine
    line_fk = 'credit_note'
    invoice_number = serializers.CharField(source='invoice.number', read_only=True)

    class Meta:
        model = CreditNote
        fields = ['id', 'number', 'invoice', 'invoice_number', 'account', 'account_name', 'contact', 'contact_name',
                  'status', 'issue_date', 'reason', 'tax_rate', 'notes', 'subtotal', 'tax_amount', 'total', 'lines', 'created_at']
        read_only_fields = ['number', 'account', 'contact', 'status', 'issue_date', 'tax_rate', 'subtotal', 'total',
                            'created_at']

    def validate_invoice(self, invoice):
        if self.instance is not None and invoice.pk != self.instance.invoice_id:
            raise serializers.ValidationError('A credit note stays on its invoice.')
        if invoice.status not in (Invoice.Status.ISSUED, Invoice.Status.PARTIAL, Invoice.Status.PAID):
            raise serializers.ValidationError('Only an issued, not void, invoice can be credited.')
        return invoice

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError('Say why the invoice is corrected.')
        return value

    def validate(self, attrs):
        if self.instance is not None and self.instance.status != CreditNote.Status.DRAFT:
            raise serializers.ValidationError('An issued credit note cannot be changed.')
        return attrs

    def apply_defaults(self, validated, company):
        inv = validated['invoice']
        # Same buyer and tax as the invoice it corrects.
        validated.update(account=inv.account, contact=inv.contact, deal=inv.deal, tax_rate=inv.tax_rate)
