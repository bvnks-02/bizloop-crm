"""Finance calculations. All money math lives here so it is tested in one place (constitution II)."""

from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction as db_transaction
from django.db.models import Count, DecimalField, F, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from .models import (ZERO, Budget, Category, Commission, MoneyAccount, RecurringExpense, Transaction,
                     account_balances)

MONEY_FIELD = DecimalField(max_digits=14, decimal_places=2)
CENT = Decimal('0.01')


def q2(value):
    return (value or ZERO).quantize(CENT)


def active_tx():
    return Transaction.objects.filter(voided=False)


def _sum(qs):
    return q2(qs.aggregate(s=Coalesce(Sum('amount'), ZERO, output_field=MONEY_FIELD))['s'])


# ---------------------------------------------------------------- project economics

# Refunds to the client lower the project's revenue; they are not a direct cost (audit 1.7).
REFUNDS = {'kind': Transaction.Kind.EXPENSE, 'refund__isnull': False}
DIRECT_COSTS = {'kind': Transaction.Kind.EXPENSE, 'commission__isnull': True, 'refund__isnull': True}


def project_revenue(tx):
    return _sum(tx.filter(kind=Transaction.Kind.INCOME)) - _sum(tx.filter(**REFUNDS))


def project_economics(project):
    tx = active_tx().filter(project=project)
    revenue = project_revenue(tx)
    direct = _sum(tx.filter(**DIRECT_COSTS))
    invoiced = q2(project.invoices.exclude(status='VOID').aggregate(
        s=Coalesce(Sum('total'), ZERO, output_field=MONEY_FIELD))['s'])
    commissions = q2(project.commissions.exclude(status=Commission.Status.CANCELLED).aggregate(
        s=Coalesce(Sum('amount'), ZERO, output_field=MONEY_FIELD))['s'])
    margin = revenue - direct - commissions
    return {
        'invoiced': invoiced,
        'revenue': revenue,
        'direct_expenses': direct,
        'commissions': commissions,
        'margin': q2(margin),
        'margin_percent': q2(margin * 100 / revenue) if revenue else None,
    }


def _project_sum(**filters):
    rows = (active_tx().filter(project_id=OuterRef('project_id'), **filters).order_by()
            .values('project_id').annotate(s=Sum('amount')).values('s')[:1])
    return Coalesce(Subquery(rows, output_field=MONEY_FIELD), ZERO, output_field=MONEY_FIELD)


def _paid_out():
    from .models import CommissionPayout
    rows = (CommissionPayout.objects.filter(commission_id=OuterRef('pk'), voided=False).order_by()
            .values('commission_id').annotate(s=Sum('amount')).values('s')[:1])
    return Coalesce(Subquery(rows, output_field=MONEY_FIELD), ZERO, output_field=MONEY_FIELD)


def with_commission_bases(qs):
    """Annotate project revenue, direct costs and paid-out amount so a commission list costs one query (B5-09)."""
    return qs.annotate(base_revenue=_project_sum(kind=Transaction.Kind.INCOME) - _project_sum(**REFUNDS),
                       base_direct=_project_sum(**DIRECT_COSTS), base_paid=_paid_out())


def compute_commission_amount(commission):
    """What the contributor has earned so far: percentages follow the cash the client has actually paid."""
    if commission.basis == Commission.Basis.FIXED:
        return q2(commission.fixed_amount)
    tx = active_tx().filter(project_id=commission.project_id)
    revenue = getattr(commission, 'base_revenue', None)
    if revenue is None:
        revenue = project_revenue(tx)
    revenue = max(q2(revenue), ZERO)
    if commission.basis == Commission.Basis.PERCENT_MARGIN:
        direct = getattr(commission, 'base_direct', None)
        if direct is None:
            direct = _sum(tx.filter(**DIRECT_COSTS))
        base = max(revenue - q2(direct), ZERO)
    else:
        base = revenue
    return q2(base * commission.rate / Decimal(100))


def commission_paid(commission):
    paid = getattr(commission, 'base_paid', None)
    if paid is None:
        paid = commission.payouts.filter(voided=False).aggregate(
            s=Coalesce(Sum('amount'), ZERO, output_field=MONEY_FIELD))['s']
    return q2(paid)


def commission_due(commission):
    if commission.status not in (Commission.Status.APPROVED, Commission.Status.PAID):
        return ZERO
    return max(compute_commission_amount(commission) - commission_paid(commission), ZERO)


def payout_category():
    cat, _ = Category.objects.get_or_create(name='Contributor payouts', kind=Category.Kind.EXPENSE)
    return cat


def _settle_status(commission, earned, paid):
    """PAID means "nothing due right now"; a later client payment makes it APPROVED (due) again."""
    commission.amount = earned
    commission.status = Commission.Status.PAID if paid >= earned and paid > ZERO else Commission.Status.APPROVED


@db_transaction.atomic
def pay_commission(commission, money_account, user, amount=None, paid_on=None):
    """Pay what is due now on an approved commission (all of it by default) as one payout (audit B5-03).
    The caller holds the commission row lock."""
    from .models import CommissionPayout
    if commission.status not in (Commission.Status.APPROVED, Commission.Status.PAID):
        raise ValueError('Only an approved commission can be paid; approve it first.')
    earned = compute_commission_amount(commission)
    paid = commission_paid(commission)
    due = max(earned - paid, ZERO)
    if due <= ZERO:
        raise ValueError('Nothing is due on this commission yet: it follows what the client has paid.')
    amount = q2(amount) if amount is not None else due
    if amount <= ZERO or amount > due:
        raise ValueError(f'Enter an amount between 0 and what is due ({due} DA).')
    on = paid_on or timezone.localdate()
    payout = CommissionPayout.objects.create(commission=commission, amount=amount, date=on,
                                             money_account=money_account, paid_by=user)
    tx = Transaction.objects.create(
        kind=Transaction.Kind.EXPENSE, amount=amount, date=on,
        money_account=money_account, category=payout_category(), branch=commission.project.branch,
        project=commission.project, commission=commission, commission_payout=payout, created_by=user,
        description=f'Commission: {commission.contributor.get_full_name() or commission.contributor.username}'
                    f' · {commission.project.name}')
    _settle_status(commission, earned, paid + amount)
    commission.paid_at, commission.paid_by = on, user
    commission.save(update_fields=['amount', 'status', 'paid_at', 'paid_by'])
    return payout, tx


@db_transaction.atomic
def reverse_payout(payout, user, reason):
    """Undo a wrong payout (wrong account or amount): void it and its transaction (audit B5-04)."""
    if payout.voided:
        raise ValueError('This payout is already reversed.')
    now = timezone.now()
    payout.voided, payout.void_reason, payout.voided_by, payout.voided_at = True, reason, user, now
    payout.save(update_fields=['voided', 'void_reason', 'voided_by', 'voided_at'])
    Transaction.objects.filter(commission_payout=payout).update(voided=True, void_reason=f'Payout reversed: {reason}')
    commission = payout.commission
    _settle_status(commission, compute_commission_amount(commission), commission_paid(commission))
    commission.save(update_fields=['amount', 'status'])
    return payout


@db_transaction.atomic
def transfer(from_account, to_account, amount, on_date, user, description=''):
    if from_account.pk == to_account.pk:
        raise ValueError('Choose two different accounts')
    out = Transaction.objects.create(kind=Transaction.Kind.TRANSFER_OUT, amount=amount, date=on_date,
                                     money_account=from_account, created_by=user,
                                     description=description or f'Transfer to {to_account.name}')
    inn = Transaction.objects.create(kind=Transaction.Kind.TRANSFER_IN, amount=amount, date=on_date,
                                     money_account=to_account, created_by=user, transfer_pair=out,
                                     description=description or f'Transfer from {from_account.name}')
    Transaction.objects.filter(pk=out.pk).update(transfer_pair=inn)
    out.transfer_pair = inn
    return out, inn


@db_transaction.atomic
def void_transaction(tx, reason):
    if tx.voided:
        return tx
    tx.voided = True
    tx.void_reason = reason
    tx.save(update_fields=['voided', 'void_reason'])
    if tx.transfer_pair_id:
        Transaction.objects.filter(pk=tx.transfer_pair_id).update(voided=True, void_reason=reason)
    return tx


# ---------------------------------------------------------------- recurring

def run_recurring(today=None):
    """Propose the recurring expenses that fell due; nothing is posted as paid without a click (audit B5-05).
    Only the latest missed period is proposed (an old next_date does not back-fill months at once).
    Idempotent per (recurring, period). Returns the new proposals."""
    from .models import RecurringProposal
    today = today or timezone.localdate()
    created = []
    for rec in RecurringExpense.objects.filter(is_active=True, next_date__lte=today):
        with db_transaction.atomic():
            rec = RecurringExpense.objects.select_for_update().get(pk=rec.pk)
            periods = []
            while rec.next_date <= today:
                periods.append(rec.next_date)
                rec.advance()
            rec.save(update_fields=['next_date', 'day_of_month'])
            if not periods:
                continue
            proposal, new = RecurringProposal.objects.get_or_create(
                recurring=rec, due_date=periods[-1],
                defaults={'amount': rec.amount, 'skipped_periods': len(periods) - 1})
            if new:
                created.append(proposal)
    return created


@db_transaction.atomic
def confirm_recurring(proposal, user, amount=None, on_date=None, money_account=None):
    """Post the expense of a proposal, as the person who confirmed it was paid."""
    from .models import RecurringProposal
    proposal = RecurringProposal.objects.select_for_update().select_related(
        'recurring__category', 'recurring__money_account').get(pk=proposal.pk)
    if proposal.status != RecurringProposal.Status.PENDING:
        raise ValueError(f'This proposal is already {proposal.get_status_display().lower()}.')
    rec = proposal.recurring
    amount = q2(amount if amount is not None else proposal.amount)
    if amount <= ZERO:
        raise ValueError('Enter an amount above zero.')
    tx = Transaction.objects.create(
        kind=Transaction.Kind.EXPENSE, amount=amount, date=on_date or proposal.due_date,
        money_account=money_account or rec.money_account, category=rec.category, branch=rec.branch,
        recurring=rec, created_by=user, description=f'Recurring: {rec.name}')
    proposal.status, proposal.transaction = RecurringProposal.Status.CONFIRMED, tx
    proposal.decided_by, proposal.decided_at = user, timezone.now()
    proposal.save(update_fields=['status', 'transaction', 'decided_by', 'decided_at'])
    return proposal, tx


@db_transaction.atomic
def skip_recurring(proposal, user, note):
    from .models import RecurringProposal
    proposal = RecurringProposal.objects.select_for_update().get(pk=proposal.pk)
    if proposal.status != RecurringProposal.Status.PENDING:
        raise ValueError(f'This proposal is already {proposal.get_status_display().lower()}.')
    proposal.status, proposal.note = RecurringProposal.Status.SKIPPED, note
    proposal.decided_by, proposal.decided_at = user, timezone.now()
    proposal.save(update_fields=['status', 'note', 'decided_by', 'decided_at'])
    return proposal


# ---------------------------------------------------------------- reports

def month_start(d):
    return d.replace(day=1)


def add_months(d, n):
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def summary():
    balances = account_balances()
    accounts = list(MoneyAccount.objects.values('id', 'name', 'kind', 'is_active'))
    for a in accounts:
        a['balance'] = q2(balances.get(a['id']))
    capital = q2(sum(balances.values(), ZERO))
    tx = active_tx()
    contributed = _sum(tx.filter(kind=Transaction.Kind.CAPITAL_IN))
    withdrawn = _sum(tx.filter(kind=Transaction.Kind.CAPITAL_OUT))
    opening = q2(sum((a.opening_balance for a in MoneyAccount.objects.all()), ZERO))
    total_income = _sum(tx.filter(kind=Transaction.Kind.INCOME))
    total_expense = _sum(tx.filter(kind=Transaction.Kind.EXPENSE))

    today = timezone.localdate()
    this_month = month_start(today)
    m_tx = tx.filter(date__gte=this_month)
    burn = monthly_burn()
    runway = q2(max(capital, ZERO) / burn) if burn > ZERO else None
    from sales.models import Invoice
    receivable = q2(Invoice.objects.filter(status__in=Invoice.OPEN).aggregate(
        s=Coalesce(Sum(F('total') - F('amount_credited') - F('amount_paid')), ZERO, output_field=MONEY_FIELD))['s'])
    overdue = q2(Invoice.objects.filter(Invoice.overdue_q(today)).aggregate(
        s=Coalesce(Sum(F('total') - F('amount_credited') - F('amount_paid')), ZERO, output_field=MONEY_FIELD))['s'])
    # Earned and not yet paid out, on every live commission (one query; amounts follow client cash).
    pending_commissions = q2(sum((max(compute_commission_amount(c) - commission_paid(c), ZERO)
                                  for c in with_commission_bases(Commission.objects.exclude(status='CANCELLED'))),
                                 ZERO))
    return {
        'capital': capital,
        'accounts': accounts,
        'invested_capital': q2(opening + contributed - withdrawn),
        'capital_contributed': contributed,
        'capital_withdrawn': withdrawn,
        'earned_to_date': q2(total_income - total_expense),
        'month_income': _sum(m_tx.filter(kind=Transaction.Kind.INCOME)),
        'month_expense': _sum(m_tx.filter(kind=Transaction.Kind.EXPENSE)),
        'monthly_burn': burn,
        'runway_months': runway,
        'receivable': receivable,
        'receivable_overdue': overdue,
        'pending_commissions': pending_commissions,
        'budget_alerts': budget_status(only_alerts=True),
    }


def monthly_burn(months=3):
    """Average monthly net outflow (expenses − income) over the last full `months` months; 0 if profitable."""
    today = timezone.localdate()
    end = month_start(today)
    start = add_months(end, -months)
    tx = active_tx().filter(date__gte=start, date__lt=end)
    net = _sum(tx.filter(kind=Transaction.Kind.EXPENSE)) - _sum(tx.filter(kind=Transaction.Kind.INCOME))
    return q2(max(net / months, ZERO))


def pnl(start, end):
    """Monthly profit and loss between two dates (inclusive)."""
    rows = (active_tx().filter(date__gte=start, date__lte=end, kind__in=['INCOME', 'EXPENSE'])
            .annotate(month=TruncMonth('date')).values('month', 'kind')
            .annotate(total=Sum('amount')).order_by('month'))
    months = {}
    for r in rows:
        key = r['month'].strftime('%Y-%m') if hasattr(r['month'], 'strftime') else str(r['month'])[:7]
        m = months.setdefault(key, {'month': key, 'income': ZERO, 'expense': ZERO})
        m['income' if r['kind'] == 'INCOME' else 'expense'] += r['total']
    out = []
    for key in sorted(months):
        m = months[key]
        out.append({'month': key, 'income': q2(m['income']), 'expense': q2(m['expense']),
                    'profit': q2(m['income'] - m['expense'])})
    totals = {'income': q2(sum((m['income'] for m in out), ZERO)),
              'expense': q2(sum((m['expense'] for m in out), ZERO))}
    totals['profit'] = q2(totals['income'] - totals['expense'])
    return {'months': out, 'totals': totals}


def cashflow(start, end):
    rows = (active_tx().filter(date__gte=start, date__lte=end).annotate(month=TruncMonth('date'))
            .values('month', 'kind').annotate(total=Sum('amount')).order_by('month'))
    months = {}
    for r in rows:
        key = str(r['month'])[:7]
        m = months.setdefault(key, {'month': key, 'inflow': ZERO, 'outflow': ZERO})
        if r['kind'] in ('TRANSFER_IN', 'TRANSFER_OUT'):
            continue
        m['inflow' if r['kind'] in Transaction.INFLOW else 'outflow'] += r['total']
    return [{'month': k, 'inflow': q2(v['inflow']), 'outflow': q2(v['outflow']),
             'net': q2(v['inflow'] - v['outflow'])} for k, v in sorted(months.items())]


def by_category(start, end, kind='EXPENSE'):
    rows = (active_tx().filter(date__gte=start, date__lte=end, kind=kind)
            .values('category_id', 'category__name').annotate(total=Sum('amount'), count=Count('id'))
            .order_by('-total'))
    return [{'category_id': r['category_id'], 'category': r['category__name'] or 'Uncategorised',
             'total': q2(r['total']), 'count': r['count']} for r in rows]


def by_branch(start, end):
    rows = (active_tx().filter(date__gte=start, date__lte=end, kind__in=['INCOME', 'EXPENSE'])
            .values('branch', 'kind').annotate(total=Sum('amount')))
    branches = {}
    for r in rows:
        b = branches.setdefault(r['branch'], {'branch': r['branch'], 'income': ZERO, 'expense': ZERO})
        b['income' if r['kind'] == 'INCOME' else 'expense'] += r['total']
    out = []
    for b in branches.values():
        margin = b['income'] - b['expense']
        out.append({'branch': b['branch'], 'income': q2(b['income']), 'expense': q2(b['expense']),
                    'margin': q2(margin),
                    'margin_percent': q2(margin * 100 / b['income']) if b['income'] else None})
    return sorted(out, key=lambda x: x['income'], reverse=True)


def acquisition_cost(start, end):
    """Customer acquisition cost per campaign: acquisition spend ÷ deals won from that campaign."""
    from sales.models import Campaign, Deal
    spend = dict(active_tx().filter(date__gte=start, date__lte=end, kind='EXPENSE', campaign__isnull=False)
                 .values_list('campaign_id').annotate(s=Sum('amount')))
    won = dict(Deal.objects.filter(stage='WON', closed_at__date__gte=start, closed_at__date__lte=end,
                                   campaign__isnull=False)
               .values_list('campaign_id').annotate(c=Count('id')))
    won_value = dict(Deal.objects.filter(stage='WON', closed_at__date__gte=start, closed_at__date__lte=end,
                                         campaign__isnull=False)
                     .values_list('campaign_id').annotate(v=Sum('value')))
    leads = dict(Campaign.objects.filter(leads__created_at__date__gte=start, leads__created_at__date__lte=end)
                 .values_list('id').annotate(c=Count('leads')))
    out = []
    for c in Campaign.objects.filter(id__in=set(spend) | set(won) | set(leads)):
        s = q2(spend.get(c.id))
        w = won.get(c.id, 0)
        out.append({'campaign_id': c.id, 'campaign': c.name, 'channel': c.channel, 'spend': s,
                    'leads': leads.get(c.id, 0), 'clients_won': w, 'won_value': q2(won_value.get(c.id)),
                    'cac': q2(s / w) if w else None})
    total_acq = _sum(active_tx().filter(date__gte=start, date__lte=end, kind='EXPENSE',
                                        category__is_acquisition=True))
    total_won = Deal.objects.filter(stage='WON', closed_at__date__gte=start, closed_at__date__lte=end).count()
    return {'campaigns': sorted(out, key=lambda x: x['spend'], reverse=True),
            'overall': {'acquisition_spend': total_acq, 'clients_won': total_won,
                        'cac': q2(total_acq / total_won) if total_won else None}}


def budget_status(only_alerts=False):
    today = timezone.localdate()
    start = month_start(today)
    spent = dict(active_tx().filter(kind='EXPENSE', date__gte=start, date__lte=today)
                 .values_list('category_id').annotate(s=Sum('amount')))
    out = []
    for b in Budget.objects.select_related('category'):
        s = q2(spent.get(b.category_id))
        pct = q2(s * 100 / b.monthly_limit)
        alert = pct >= b.alert_percent
        if only_alerts and not alert:
            continue
        out.append({'budget_id': b.id, 'category_id': b.category_id, 'category': b.category.name,
                    'limit': q2(b.monthly_limit), 'spent': s, 'percent': pct, 'alert': alert,
                    'exceeded': s > b.monthly_limit})
    return out


def default_range(request):
    today = timezone.localdate()
    try:
        start = date.fromisoformat(request.query_params.get('start', ''))
    except ValueError:
        start = add_months(month_start(today), -11)
    try:
        end = date.fromisoformat(request.query_params.get('end', ''))
    except ValueError:
        end = today
    if start > end:
        start, end = end, start
    if (end - start) > timedelta(days=3700):
        start = end - timedelta(days=3700)
    return start, end


def projects_report(limit=200):
    """Profitability of every project in a fixed number of queries."""
    from delivery.models import Project
    from sales.models import Invoice
    projects = list(Project.objects.exclude(status='CANCELLED').order_by('-created_at')
                    .values('id', 'name', 'branch', 'status', 'budget')[:limit])
    ids = [p['id'] for p in projects]
    tx = active_tx().filter(project_id__in=ids)
    revenue = dict(tx.filter(kind='INCOME').values_list('project_id').annotate(s=Sum('amount')))
    for pid, s in tx.filter(**REFUNDS).values_list('project_id').annotate(s=Sum('amount')):
        revenue[pid] = (revenue.get(pid) or ZERO) - s
    direct = dict(tx.filter(**DIRECT_COSTS).values_list('project_id').annotate(s=Sum('amount')))
    invoiced = dict(Invoice.objects.filter(project_id__in=ids).exclude(status='VOID')
                    .values_list('project_id').annotate(s=Sum('total')))
    comm = dict(Commission.objects.filter(project_id__in=ids).exclude(status='CANCELLED')
                .values_list('project_id').annotate(s=Sum('amount')))
    out = []
    for p in projects:
        rev, dx, cm = q2(revenue.get(p['id'])), q2(direct.get(p['id'])), q2(comm.get(p['id']))
        margin = rev - dx - cm
        out.append({'project_id': p['id'], 'project': p['name'], 'branch': p['branch'], 'status': p['status'],
                    'budget': q2(p['budget']), 'invoiced': q2(invoiced.get(p['id'])), 'revenue': rev,
                    'direct_expenses': dx, 'commissions': cm, 'margin': q2(margin),
                    'margin_percent': q2(margin * 100 / rev) if rev else None})
    return out
