import { AlertTriangle, Building2, CircleDollarSign, ClipboardList, FolderKanban, Handshake, Inbox, TrendingUp, UserRound, Activity } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { HBar } from '../components/Charts';
import { Badge, Card, CardHeader, Empty, ErrorBox, Loading, PageHeader, Stat, StatusBadge } from '../components/ui';
import { useAuth } from '../lib/auth';
import { DEAL_STAGES, LEAD_SOURCES, labelOf, PRIORITIES, TASK_STATUSES } from '../lib/choices';
import { money, number, relative } from '../lib/format';
import { useItem } from '../lib/hooks';
import { useI18n } from '../lib/i18n';

export default function Dashboard() {
  const { t } = useI18n();
  const { user } = useAuth();
  const navigate = useNavigate();
  const { data, isLoading, error } = useItem('/dashboard/');
  if (isLoading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const d = data;
  const hour = new Date().getHours();
  const greet = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';

  return (
    <div className="space-y-6">
      <PageHeader title={`${t(greet)}, ${user?.first_name || user?.name}`} subtitle={t("Here's what needs your attention today.")} />

      {/* Money first for roles that see it; personal work first for everyone else (audit 3.2). */}
      <div className="flex flex-col gap-6">
      <div className={d.finance ? 'order-1 empty:hidden' : 'order-3 empty:hidden'}>
      {d.finance && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <Stat label={t('Capital')} value={money(d.finance.capital, { compact: true })} icon={CircleDollarSign} onClick={() => navigate('/finance')} />
          <Stat label={t('Income this month')} value={money(d.finance.month_income, { compact: true })} tone="green" />
          <Stat label={t('Expenses this month')} value={money(d.finance.month_expense, { compact: true })} tone="red" />
          <Stat label={t('Receivable')} value={money(d.finance.receivable, { compact: true })} icon={AlertTriangle}
            sub={Number(d.finance.receivable_overdue) > 0 ? `${money(d.finance.receivable_overdue, { compact: true })} ${t('overdue')}` : t('Unpaid invoices')}
            tone={Number(d.finance.receivable_overdue) > 0 ? 'red' : undefined} onClick={() => navigate('/invoices?overdue=1')} />
          <Stat label={t('Runway')} value={d.finance.runway_months ? `${number(Number(d.finance.runway_months).toFixed(1))} ${t('months')}` : Number(d.finance.capital) > 0 ? '∞' : '—'}
            sub={d.finance.budget_alerts ? `${d.finance.budget_alerts} ${t('budget alerts')}` : d.finance.runway_months ? undefined : t('No net spending')} />
        </div>
      )}

      </div>
      <div className={d.finance ? 'order-2 empty:hidden' : 'order-1 empty:hidden'}>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label={t('My open tasks')} value={number(d.my_tasks.open)} icon={ClipboardList}
          sub={`${d.my_tasks.due_today} ${t('due today')} · ${d.my_tasks.overdue} ${t('overdue')}`}
          tone={d.my_tasks.overdue ? 'red' : undefined} onClick={() => navigate('/tasks')} />
        <Stat label={t('Active projects')} value={number(d.projects.active)} icon={FolderKanban}
          sub={`${d.projects.planned} ${t('planned')} · ${d.projects.overdue} ${t('late')}`} onClick={() => navigate('/projects')} />
        {d.sales && <Stat label={t('Pipeline value')} value={money(d.sales.pipeline_value, { compact: true })} icon={Handshake}
          sub={`${d.sales.open_deals} ${t('open deals')}`} onClick={() => navigate('/deals')} />}
        {d.sales && <Stat label={t('Won this month')} value={money(d.sales.won_value_this_month, { compact: true })} icon={TrendingUp}
          sub={`${d.sales.won_this_month} ${t(d.sales.won_this_month === 1 ? 'deal' : 'deals')} · ${t('win rate')} ${d.sales.win_rate_90d ?? '—'}%`} tone="green" />}
        {!d.sales && d.counts && <Stat label={t('Accounts')} value={number(d.counts.accounts.total)} icon={Building2}
          sub={`+${d.counts.accounts.this_month} ${t('this month')}`} onClick={() => navigate('/accounts')} />}
        {!d.sales && d.counts && <Stat label={t('Contacts')} value={number(d.counts.contacts.total)} icon={UserRound}
          sub={`+${d.counts.contacts.this_month} ${t('this month')}`} onClick={() => navigate('/contacts')} />}
      </div>

      </div>
      <div className={d.finance ? 'order-3 empty:hidden' : 'order-4 empty:hidden'}>
      {d.sales && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title={t('Open pipeline by stage')} action={<Link to="/deals" className="text-xs font-semibold text-brand">{t('Open board')}</Link>} />
            <div className="p-5">
              {d.sales.stages.length === 0 ? <Empty /> : (
                <HBar rows={d.sales.stages.map((s) => ({ label: `${t(labelOf(DEAL_STAGES, s.stage))} (${s.count})`, total: s.value }))} />
              )}
            </div>
          </Card>
          <Card>
            <CardHeader title={t('Leads by source (90 days)')} action={<Badge tone="violet"><Inbox size={12} /> {d.sales.new_leads_this_month} {t('this month')}</Badge>} />
            <div className="p-5">
              {d.sales.leads_by_source.length === 0 ? <Empty /> : (
                <HBar color="#F59E0B" format={(v) => v} rows={d.sales.leads_by_source.map((s) => ({
                  label: `${t(labelOf(LEAD_SOURCES, s.source))} · ${s.converted} ${t('converted')}`, total: s.leads,
                }))} />
              )}
            </div>
          </Card>
        </div>
      )}

      </div>
      <div className={d.finance ? 'order-4 empty:hidden' : 'order-5 empty:hidden'}>
      {d.team_tasks && (
        <Card>
          <CardHeader title={t('Team execution')} />
          <div className="grid grid-cols-3 divide-x divide-ink-100 dark:divide-ink-800 rtl:divide-x-reverse">
            {[['Open tasks', d.team_tasks.open, ClipboardList], ['Overdue', d.team_tasks.overdue, AlertTriangle], ['Blocked', d.team_tasks.blocked, Activity]].map(([l, v, I]) => (
              <Link key={l} to={`/tasks${l === 'Blocked' ? '?status=BLOCKED' : l === 'Overdue' ? '?overdue=1' : ''}`} className="p-5 text-center hover:bg-ink-50 dark:hover:bg-ink-800/50">
                <I size={18} className="mx-auto text-brand" />
                <p className="mt-2 font-display text-2xl font-bold">{v}</p>
                <p className="text-xs text-ink-500">{t(l)}</p>
              </Link>
            ))}
          </div>
        </Card>
      )}
      </div>
      <div className={d.finance ? 'order-5 empty:hidden' : 'order-2 empty:hidden'}>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title={t('My tasks')} action={<Link to="/tasks" className="text-xs font-semibold text-brand">{t('View all')}</Link>} />
          {d.my_tasks.top.length === 0 ? <Empty title={t('No open tasks. Nice!')} /> : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {d.my_tasks.top.map((task) => (
                <li key={task.id}>
                  <Link to={`/tasks/${task.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/50">
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{task.title}</span>
                      <span className="block text-xs text-ink-500">{task.project || t('Personal')}{task.due_at && ` · ${relative(task.due_at)}`}</span>
                    </span>
                    <span className="flex shrink-0 gap-1.5"><StatusBadge value={task.priority} list={PRIORITIES} /><StatusBadge value={task.status} list={TASK_STATUSES} /></span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {(d.sales || d.follow_ups.length > 0) && (
        <Card>
          <CardHeader title={t('Follow-ups this week')} />
          {d.follow_ups.length === 0 ? <Empty /> : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {d.follow_ups.map((f) => (
                <li key={f.id}>
                  <Link to={`/activities/${f.id}`} className="block px-5 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/50">
                    <span className="block text-sm font-medium">{f.title}</span>
                    <span className="block text-xs text-ink-500">{f.contact} · {relative(f.due_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        )}
      </div>

      </div>
      </div>
    </div>
  );
}
