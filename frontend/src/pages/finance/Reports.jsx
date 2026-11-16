import { useState } from 'react';
import { Link } from 'react-router-dom';
import { BarChart, HBar } from '../../components/Charts';
import { Card, CardHeader, cx, Empty, Field, Input, Loading, PageHeader, Tabs } from '../../components/ui';
import { BRANCHES, labelOf, LEAD_SOURCES } from '../../lib/choices';
import { money, monthLabel } from '../../lib/format';
import { useItem } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

function useReport(name, range) {
  return useItem(`/finance/reports/${name}/?start=${range.start}&end=${range.end}`);
}

const pct = (v) => (v === null || v === undefined ? '—' : `${v}%`);
const Num = ({ v, sign }) => <span className={cx('tabular-nums', sign && Number(v) < 0 && 'text-red-600', sign && Number(v) > 0 && 'text-emerald-600')}>{money(v)}</span>;

function Table({ head, rows }) {
  if (!rows.length) return <Empty />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-ink-50 dark:bg-ink-800/50 text-[11px] uppercase tracking-wide text-ink-500">
          <tr>{head.map((h, i) => <th key={h} className={cx('px-4 py-2.5', i ? 'text-end' : 'text-start')}>{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-ink-100 dark:divide-ink-800">
          {rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={cx('px-4 py-2.5', j ? 'text-end' : 'text-start')}>{c}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

export default function Reports() {
  const { t } = useI18n();
  const now = new Date();
  const [range, setRange] = useState({ start: `${now.getFullYear()}-01-01`, end: now.toISOString().slice(0, 10) });
  const [tab, setTab] = useState('pnl');
  const pnl = useReport('pnl', range);
  const cash = useReport('cashflow', range);
  const cats = useReport('categories', range);
  const branches = useReport('branches', range);
  const cac = useReport('acquisition', range);
  const projects = useReport('projects', range);

  return (
    <div className="space-y-6">
      <PageHeader title={t('Reports')} subtitle={t('Revenue ≠ profit ≠ contributor compensation')}
        actions={<div className="flex gap-2">
          <Field label={t('From')}><Input type="date" value={range.start} onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} /></Field>
          <Field label={t('To')}><Input type="date" value={range.end} onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} /></Field>
        </div>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'pnl', label: 'Profit & loss' }, { value: 'cash', label: 'Cash flow' },
        { value: 'cats', label: 'Spending' }, { value: 'branches', label: 'Branches' }, { value: 'cac', label: 'Acquisition cost' }, { value: 'projects', label: 'Projects' }]} />

      {tab === 'pnl' && (pnl.isLoading ? <Loading /> : (
        <Card>
          <CardHeader title={`${t('Profit')}: ${money(pnl.data.data.totals.profit)}`} />
          <div className="p-5"><BarChart data={pnl.data.data.months.map((m) => ({ ...m, label: monthLabel(m.month) }))}
            series={[{ key: 'income', label: t('Income'), color: '#10B981' }, { key: 'expense', label: t('Expenses'), color: '#F59E0B' }]} /></div>
          <Table head={[t('Month'), t('Income'), t('Expenses'), t('Profit')]}
            rows={[...pnl.data.data.months.map((m) => [monthLabel(m.month), <Num key="i" v={m.income} />, <Num key="e" v={m.expense} />, <Num key="p" v={m.profit} sign />]),
              [<b key="t">{t('Total')}</b>, <Num key="i" v={pnl.data.data.totals.income} />, <Num key="e" v={pnl.data.data.totals.expense} />, <Num key="p" v={pnl.data.data.totals.profit} sign />]]} />
        </Card>
      ))}
      {tab === 'cash' && (cash.isLoading ? <Loading /> : (
        <Card>
          <div className="p-5"><BarChart data={cash.data.data.map((m) => ({ ...m, label: monthLabel(m.month) }))}
            series={[{ key: 'inflow', label: t('In'), color: '#7C3AED' }, { key: 'outflow', label: t('Out'), color: '#F59E0B' }]} /></div>
          <Table head={[t('Month'), t('In'), t('Out'), t('Net')]} rows={cash.data.data.map((m) => [monthLabel(m.month), <Num key="i" v={m.inflow} />, <Num key="o" v={m.outflow} />, <Num key="n" v={m.net} sign />])} />
        </Card>
      ))}
      {tab === 'cats' && (cats.isLoading ? <Loading /> : (
        <Card><CardHeader title={t('Spending by category')} /><div className="p-5">
          {cats.data.data.length ? <HBar color="#F59E0B" rows={cats.data.data.map((c) => ({ label: `${c.category} (${c.count})`, total: c.total }))} /> : <Empty />}</div></Card>
      ))}
      {tab === 'branches' && (branches.isLoading ? <Loading /> : (
        <Card><Table head={[t('Branch'), t('Income'), t('Expenses'), t('Margin'), '%']}
          rows={branches.data.data.map((b) => [t(labelOf(BRANCHES, b.branch)), <Num key="i" v={b.income} />, <Num key="e" v={b.expense} />, <Num key="m" v={b.margin} sign />, pct(b.margin_percent)])} /></Card>
      ))}
      {tab === 'cac' && (cac.isLoading ? <Loading /> : (
        <Card>
          <CardHeader title={`${t('Overall cost per client')}: ${cac.data.data.overall.cac ? money(cac.data.data.overall.cac) : '—'}`} />
          <p className="px-5 pt-3 text-xs text-ink-500">{t('Acquisition spend')} {money(cac.data.data.overall.acquisition_spend)} · {cac.data.data.overall.clients_won} {t('clients won')}</p>
          <Table head={[t('Campaign'), t('Spend'), t('Leads'), t('Clients won'), t('Won value'), t('Cost per client')]}
            rows={cac.data.data.campaigns.map((c) => [`${c.campaign} · ${t(labelOf(LEAD_SOURCES, c.channel))}`, <Num key="s" v={c.spend} />, c.leads, c.clients_won, <Num key="w" v={c.won_value} />, c.cac ? money(c.cac) : '—'])} />
        </Card>
      ))}
      {tab === 'projects' && (projects.isLoading ? <Loading /> : (
        <Card><Table head={[t('Project'), t('Invoiced'), t('Received'), t('Direct costs'), t('Commissions'), t('Margin'), '%']}
          rows={projects.data.data.map((p) => [<Link key="n" to={`/projects/${p.project_id}`} className="font-medium text-brand">{p.project}</Link>, <Num key="i" v={p.invoiced} />,
            <Num key="r" v={p.revenue} />, <Num key="d" v={p.direct_expenses} />, <Num key="c" v={p.commissions} />, <Num key="m" v={p.margin} sign />, pct(p.margin_percent)])} /></Card>
      ))}
    </div>
  );
}
