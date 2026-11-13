"""Money-moving operations for sales documents. Each runs in one DB transaction with the invoice row locked."""
from django.db import transaction
from rest_framework.exceptions import ValidationError

from core.audit import AuditLog, record, snapshot

from .models import Invoice


@transaction.atomic
def record_payment(serializer, user):
    """Save a validated PaymentSerializer. Status and balance are re-checked after locking the invoice,
    so two simultaneous payments cannot overpay it (audit B4-03)."""
    from finance.models import Category, Transaction
    invoice = (Invoice.objects.select_for_update(of=('self',)).select_related('project', 'deal__campaign', 'account')
               .get(pk=serializer.validated_data['invoice'].pk))
    if invoice.status not in (Invoice.Status.ISSUED, Invoice.Status.PARTIAL):
        raise ValidationError('Payments can only be recorded on an issued, unpaid invoice.')
    amount = serializer.validated_data['amount']
    if amount > invoice.balance_due:
        raise ValidationError({'amount': f'More than the balance due ({invoice.balance_due} DA).'})
    serializer.validated_data['invoice'] = invoice
    payment = serializer.save(created_by=user)
    category, _ = Category.objects.get_or_create(name='Client payments', kind=Category.Kind.INCOME)
    branch = (invoice.project.branch if invoice.project_id else
              invoice.deal.branch if invoice.deal_id else 'GENERAL')
    Transaction.objects.create(kind=Transaction.Kind.INCOME, amount=payment.amount, date=payment.date,
                               money_account=payment.money_account, category=category, branch=branch,
                               project=invoice.project, payment=payment, created_by=user,
                               campaign=invoice.deal.campaign if invoice.deal_id else None,
                               description=f'Payment {invoice.number} · {invoice.account.name}')
    invoice.refresh_payment_status()
    record(user, AuditLog.Action.CREATE, payment, snapshot(payment))
    return payment


def changed_fields(instance, attrs):
    """Names of the fields in `attrs` whose value differs from `instance` (lines compared by content)."""
    out = []
    for name, value in attrs.items():
        if name == 'lines':
            current = [(l.service_id, l.description, l.quantity, l.unit_price) for l in instance.lines.all()]
            new = [(getattr(l.get('service'), 'pk', l.get('service')), l['description'], l['quantity'],
                    l['unit_price']) for l in value]
            if current != new:
                out.append(name)
        elif getattr(instance, name) != value:
            out.append(name)
    return out


SELLER_FIELDS = ['legal_name', 'trade_name', 'legal_form', 'capital', 'address', 'phone', 'email', 'website', 'nif',
                 'nis', 'rc', 'ai', 'bank_name', 'rib', 'ccp', 'tax_exemption_text', 'legal_footer']


def seller_block(company):
    return {f: getattr(company, f) for f in SELLER_FIELDS}


def buyer_block(account):
    return {'name': account.legal_name or account.name, 'address': account.billing_address or
            ', '.join(v for v in (account.address, account.city) if v),
            'nif': account.nif, 'nis': account.nis, 'rc': account.rc, 'ai': account.ai,
            'email': account.email or '', 'phone': account.phone or ''}


@transaction.atomic
def issue_credit_note(credit_note, user):
    """Number and issue a draft credit note; lowers what the client owes on the invoice (audit B4-06)."""
    from django.utils import timezone

    from .models import CreditNote
    note = CreditNote.objects.select_for_update(of=('self',)).get(pk=credit_note.pk)
    invoice = Invoice.objects.select_for_update(of=('self',)).get(pk=note.invoice_id)
    if note.status != CreditNote.Status.DRAFT:
        raise ValidationError('Only a draft credit note can be issued.')
    if invoice.status not in (Invoice.Status.ISSUED, Invoice.Status.PARTIAL, Invoice.Status.PAID):
        raise ValidationError('The invoice must be issued and not void.')
    note.recalculate()
    if note.total <= 0:
        raise ValidationError('A credit note needs at least one line and a total above zero.')
    if note.total > invoice.net_total:
        raise ValidationError({'total': f'More than what is left on the invoice ({invoice.net_total} DA).'})
    before = snapshot(note)
    note.status = CreditNote.Status.ISSUED
    note.issue_date = timezone.localdate()
    note.save(update_fields=['status', 'issue_date', 'number'])
    invoice.refresh_payment_status()
    from core.audit import diff
    record(user, AuditLog.Action.UPDATE, note, diff(before, snapshot(note)))
    return note


@transaction.atomic
def record_refund(serializer, user):
    """Pay money back to the client; at most what was received beyond the invoice's net total."""
    from finance.models import Category, Transaction
    invoice = Invoice.objects.select_for_update(of=('self',)).select_related('project', 'account').get(
        pk=serializer.validated_data['invoice'].pk)
    amount = serializer.validated_data['amount']
    if amount > invoice.refundable:
        raise ValidationError({'amount': f'At most {invoice.refundable} DA can be refunded on this invoice.'})
    note = serializer.validated_data.get('credit_note')
    if note is not None and note.invoice_id != invoice.pk:
        raise ValidationError({'credit_note': 'This credit note belongs to another invoice.'})
    refund = serializer.save(created_by=user, invoice=invoice)
    category, _ = Category.objects.get_or_create(name='Client refunds', kind=Category.Kind.EXPENSE)
    Transaction.objects.create(kind=Transaction.Kind.EXPENSE, amount=refund.amount, date=refund.date,
                               money_account=refund.money_account, category=category,
                               branch=invoice.project.branch if invoice.project_id else 'GENERAL',
                               project=invoice.project, refund=refund, created_by=user,
                               description=f'Refund {invoice.number} · {invoice.account.name}')
    invoice.refresh_payment_status()
    record(user, AuditLog.Action.CREATE, refund, snapshot(refund))
    return refund
