"""Read-only consistency report over money records (audit step 0.9).

    python manage.py data_check            # text report
    python manage.py data_check --json     # machine-readable

It never writes. Each finding names the record so it can be reviewed and repaired by hand with the owner.
Exit code 0 when clean, 3 when anything was found (so a wrapper can tell the difference).
"""
import json
import re
from collections import defaultdict
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import Count, DecimalField, F, Q, Sum
from django.db.models.functions import Coalesce

from finance.models import Commission, Transaction
from sales.models import Invoice, Payment, Quote, Refund, document_totals

ZERO = Decimal('0.00')
CENT = Decimal('0.01')


def expected_totals(doc, lines):
    """Accepted (subtotal, total) pairs: the current per-line rounding, and the rule used before 1.5."""
    subtotal, _, total = document_totals(lines, doc.discount, doc.tax_rate)
    raw = sum((l.quantity * l.unit_price for l in lines), ZERO).quantize(CENT)
    taxable = max(raw - doc.discount, ZERO)
    return {(subtotal, total), (raw, (taxable + taxable * doc.tax_rate / Decimal(100)).quantize(CENT))}


class Command(BaseCommand):
    help = 'Report inconsistent invoices, payments and commissions. Read-only.'

    def add_arguments(self, parser):
        parser.add_argument('--json', action='store_true', help='Print JSON instead of text.')

    def handle(self, *args, **opts):
        findings = defaultdict(list)
        add = lambda check, **row: findings[check].append(row)  # noqa: E731

        money = DecimalField(max_digits=14, decimal_places=2)
        invoices = Invoice.objects.select_related('account').prefetch_related('lines').order_by('id')
        live_paid = dict(Payment.objects.filter(voided=False).values('invoice')
                         .annotate(s=Sum('amount')).values_list('invoice', 's'))
        refunded = dict(Refund.objects.filter(voided=False).values('invoice')
                        .annotate(s=Sum('amount')).values_list('invoice', 's'))
        for inv in invoices:
            ref = {'invoice': inv.number, 'id': inv.pk, 'status': inv.status, 'client': inv.account.name}
            accepted = expected_totals(inv, list(inv.lines.all()))
            if (inv.subtotal, inv.total) not in accepted:
                add('invoice_total_differs_from_lines', **ref, stored_total=inv.total,
                    lines_total=sorted(t for _, t in accepted)[0])
            paid = live_paid.get(inv.pk, ZERO) - refunded.get(inv.pk, ZERO)
            net = max(inv.total - inv.amount_credited, ZERO)
            if paid != inv.amount_paid:
                add('amount_paid_differs_from_payments', **ref, stored=inv.amount_paid, payments=paid)
            if paid > inv.total:
                add('paid_more_than_total', **ref, total=inv.total, paid=paid)
            if inv.status == Invoice.Status.VOID and paid > ZERO:
                add('void_with_live_payments', **ref, paid=paid)
            if inv.status == Invoice.Status.DRAFT and paid > ZERO:
                add('draft_with_payments', **ref, paid=paid)
            if inv.status == Invoice.Status.PAID and paid < net:
                add('marked_paid_but_not_fully_paid', **ref, net_total=net, paid=paid)
            if inv.status in Invoice.OPEN and net > 0 and paid >= net:
                add('fully_paid_but_not_marked_paid', **ref, net_total=net, paid=paid)

        for q in (Quote.objects.annotate(n=Count('invoices', filter=~Q(invoices__status=Invoice.Status.VOID)))
                  .filter(n__gt=1).order_by('id')):
            numbers = list(q.invoices.exclude(status=Invoice.Status.VOID).values_list('number', flat=True))
            add('quote_with_several_invoices', quote=q.number, id=q.pk, invoices=numbers)

        tx_by_payment = {t.payment_id: t for t in Transaction.objects.filter(payment__isnull=False)}
        for p in Payment.objects.select_related('invoice').order_by('id'):
            tx = tx_by_payment.get(p.pk)
            ref = {'payment': p.pk, 'invoice': p.invoice.number, 'amount': p.amount, 'voided': p.voided}
            if tx is None:
                add('payment_without_transaction', **ref)
            elif tx.voided != p.voided:
                add('payment_and_transaction_void_differ', **ref, transaction=tx.pk, transaction_voided=tx.voided)
            elif tx.amount != p.amount or tx.kind != Transaction.Kind.INCOME:
                add('payment_transaction_amount_differs', **ref, transaction=tx.pk, tx_amount=tx.amount)

        # Several payouts per commission since 1.7: compare the sum of its live payout transactions.
        paid_by_commission = dict(Transaction.objects.filter(commission__isnull=False, voided=False)
                                  .values_list('commission_id').annotate(s=Sum('amount')))
        for c in Commission.objects.select_related('contributor', 'project').filter(
                status=Commission.Status.PAID).order_by('id'):
            ref = {'commission': c.pk, 'beneficiary': c.contributor.get_username(), 'project': c.project.name,
                   'amount': c.amount}
            if c.approved_by_id is None:
                add('commission_paid_without_approval', **ref, paid_at=c.paid_at)
            elif c.approved_by_id == c.contributor_id:
                add('commission_approved_by_beneficiary', **ref)
            paid = paid_by_commission.get(c.pk)
            if paid is None:
                add('commission_paid_without_transaction', **ref)
            elif paid != c.amount:
                add('commission_transaction_amount_differs', **ref, tx_amount=paid)

        number_re = re.compile(r'^([A-Z]+)-(\d{4})-(\d+)$')
        for model, check in ((Invoice, 'invoice_number_holes'), (Quote, 'quote_number_holes')):
            per_year = defaultdict(set)
            prefix_of = {}
            for number in model.objects.exclude(number__isnull=True).values_list('number', flat=True):
                m = number_re.match(number)
                if m:
                    per_year[m.group(2)].add(int(m.group(3)))
                    prefix_of[m.group(2)] = m.group(1)
            for year, seqs in sorted(per_year.items()):
                missing = sorted(set(range(1, max(seqs) + 1)) - seqs)
                if missing:
                    add(check, year=year, missing=[f'{prefix_of[year]}-{year}-{n:04d}' for n in missing])

        unpaid_total = (Invoice.objects.filter(status__in=[Invoice.Status.ISSUED, Invoice.Status.PARTIAL])
                        .aggregate(s=Coalesce(Sum(F('total') - F('amount_credited') - F('amount_paid')), ZERO,
                                              output_field=money))['s'])
        summary = {'invoices': Invoice.objects.count(), 'payments': Payment.objects.count(),
                   'commissions': Commission.objects.count(), 'open_balance': unpaid_total,
                   'findings': sum(len(v) for v in findings.values())}

        if opts['json']:
            self.stdout.write(json.dumps({'summary': summary, 'findings': findings}, default=str, indent=2))
        else:
            self.stdout.write(f"Checked {summary['invoices']} invoices, {summary['payments']} payments, "
                              f"{summary['commissions']} commissions. Open balance {unpaid_total} DA.")
            if not findings:
                self.stdout.write(self.style.SUCCESS('No inconsistencies found.'))
            for check, rows in findings.items():
                self.stdout.write(self.style.WARNING(f'\n{check} ({len(rows)})'))
                for row in rows:
                    self.stdout.write('  ' + ', '.join(f'{k}={v}' for k, v in row.items()))
        if findings:
            raise SystemExit(3)
