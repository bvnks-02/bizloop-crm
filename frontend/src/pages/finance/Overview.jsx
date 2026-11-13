import { AlertTriangle, ArrowDownLeft, ArrowUpRight, Landmark, Plus, Wallet } from 'lucide-react';
import { Link } from 'react-router-dom';
import { BarChart } from '../../components/Charts';
import { useQuickAdd } from '../../components/QuickAdd';
import { Button, Card, CardHeader, ErrorBox, Loading, PageHeader, ProgressBar, Stat } from '../../components/ui';
import { labelOf, MONEY_ACCOUNT_KINDS } from '../../lib/choices';
import { money, monthLabel, number } from '../../lib/format';
import { useItem } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Overview() {
  const { t } = useI18n();
  const quickAdd = useQuickAdd();
  const summary = useItem('/finance/reports/summary/');
  const pnl = useItem('/finance/reports/pnl/');
  if (summary.isLoading) return <Loading />;
  if (summary.error) return <ErrorBox error={summary.error} />;
  const s = summary.data.data;
  const months = (pnl.data?.data.months || []).slice(-12).map((m) => ({ label: monthLabel(m.month), income: m.income, expense: m.expense }));
  return (
    <div className="space-y-6">
      <PageHeader title={t('Finance')} subtitle={t('Capital, cash and profitability — visible to the CEO and Sales only')}
        actions={<><Link to="/finance/transactions"><Button variant="secondary" icon={Wallet}>{t('Transactions')}</Button></Link>
          <Button icon={Plus} onClick={() => quickAdd('expense')}>{t('New expense')}</Button></>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label={t('Company capital')} value={money(s.capital, { compact: true })} icon={Landmark} sub={`${t('Invested')}: ${money(s.invested_capital, { compact: true })}`} />
        <Stat label={t('Income this month')} value={money(s.month_income, { compact: true })} icon={ArrowDownLeft} tone="green" />
        <Stat label={t('Expenses this month')} value={money(s.month_expense, { compact: true })} icon={ArrowUpRight} tone="red" />
        <Stat label={t('Runway')} value={s.runway_months ? `${number(Number(s.runway_months).toFixed(1))} ${t('months')}` : Number(s.capital) > 0 ? '∞' : '—'}
          sub={`${t('Monthly burn')}: ${money(s.monthly_burn, { compact: true })}`} />
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label={t('Earned to date')} value={money(s.earned_to_date, { compact: true })} tone={Number(s.earned_to_date) < 0 ? 'red' : 'green'} sub={t('Income − expenses, all time')} />
        <Stat label={t('Receivable')} value={money(s.receivable, { compact: true })} sub={Number(s.receivable_overdue) > 0 ? `${t('of which overdue')} ${money(s.receivable_overdue, { compact: true })}` : t('Unpaid invoices')} />
        <Stat label={t('Pending commissions')} value={money(s.pending_commissions, { compact: true })} />
        <Stat label={t('Capital in / out')} value={`${money(s.capital_contributed, { compact: true })}`} sub={`${t('Withdrawn')}: ${money(s.capital_withdrawn, { compact: true })}`} />
      </div>
      {s.budget_alerts.length > 0 && (
        <Card className="border-amber/50">
          <CardHeader title={<span className="flex items-center gap-2 text-amber-700"><AlertTriangle size={16} />{t('Budget alerts')}</span>} />
          <ul className="space-y-4 p-5">
            {s.budget_alerts.map((b) => (
              <li key={b.budget_id}><div className="mb-1 flex justify-between text-sm"><span className="font-medium">{b.category}</span>
                <span className="tabular-nums">{money(b.spent)} / {money(b.limit)} ({b.percent}%)</span></div>
                <ProgressBar value={b.percent} tone={b.exceeded ? 'red' : 'brand'} /></li>
            ))}
          </ul>
        </Card>
      )}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title={t('Income vs expenses (12 months)')} action={<Link to="/finance/reports" className="text-xs font-semibold text-brand">{t('Reports')}</Link>} />
          <div className="p-5">{months.length ? <BarChart data={months} series={[{ key: 'income', label: t('Income'), color: '#10B981' }, { key: 'expense', label: t('Expenses'), color: '#F59E0B' }]} /> : <p className="text-sm text-ink-400">{t('No data yet')}</p>}</div>
        </Card>
        <Card>
          <CardHeader title={t('Money accounts')} action={<Link to="/finance/accounts" className="text-xs font-semibold text-brand">{t('Manage')}</Link>} />
          <ul className="divide-y divide-ink-100 dark:divide-ink-800">
            {s.accounts.filter((a) => a.is_active).map((a) => (
              <li key={a.id} className="flex items-center justify-between px-5 py-3 text-sm">
                <span><span className="block font-medium">{a.name}</span><span className="text-xs text-ink-500">{t(labelOf(MONEY_ACCOUNT_KINDS, a.kind))}</span></span>
                <span className="font-semibold tabular-nums">{money(a.balance)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
