import { CheckCircle2, FileText, FolderKanban, RotateCcw, XCircle } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import RecordActions, { BackLink } from '../../components/RecordActions';
import Timeline from '../../components/Timeline';
import { Button, Card, CardHeader, ConfirmDialog, cx, DescList, Empty, ErrorBox, Loading, PageHeader, StatusBadge, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { BRANCHES, DEAL_STAGES, LEAD_SOURCES, labelOf, QUOTE_STATUSES } from '../../lib/choices';
import { date, money } from '../../lib/format';
import { FormModal } from '../../components/ui/Form';
import { useForms } from '../../lib/forms';
import { useItem, useList, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

const FLOW = ['NEW', 'CONTACTED', 'BRIEF', 'QUOTE_SENT', 'NEGOTIATION', 'WON'];

export default function DealDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can } = useAuth();
  const forms = useForms();
  const toast = useToast();
  const navigate = useNavigate();
  const { data: d, isLoading, error } = useItem(`/deals/${id}/`);
  const quotes = useList('/quotes/', { deal: id }, { enabled: can('billing') });
  const [confirm, setConfirm] = useState(null);
  const move = useSave((stage) => api.post(`/deals/${id}/move/`, { stage }), ['/deals', '/dashboard', '/projects']);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Deal not found')} /> : <ErrorBox error={error} />;
  const idx = FLOW.indexOf(d.stage);
  const closed = d.stage === 'WON' || d.stage === 'LOST';
  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/deals" label="Deals" />} title={d.title}
        subtitle={`${money(d.value)} · ${d.probability}% ${t('probability')}`}
        actions={<RecordActions item={d} path="/deals/" fields={forms.deal} title="Edit deal" listUrl="/deals" size="lg"
          canEdit={can('sales_write')} canDelete={can('ceo')}>
          {can('sales_write') && !closed && <Button icon={CheckCircle2} onClick={() => setConfirm('won')}>{t('Mark won')}</Button>}
          {can('sales_write') && !closed && <Button variant="secondary" icon={XCircle} onClick={() => setConfirm('lost')}>{t('Mark lost')}</Button>}
          {can('sales_write') && d.stage === 'LOST' && <Button variant="secondary" icon={RotateCcw} onClick={() => setConfirm('reopen')}>{t('Reopen')}</Button>}
          {can('billing') && d.account && <Button variant="secondary" icon={FileText} onClick={() => navigate(`/quotes?new=1&deal=${d.id}&account=${d.account}`)}>{t('New quote')}</Button>}
          {d.project_id && <Link to={`/projects/${d.project_id}`}><Button variant="secondary" icon={FolderKanban}>{t('Project')}</Button></Link>}
        </RecordActions>} />
      <Card className="p-4">
        <ol className="flex flex-wrap gap-1.5">
          {FLOW.map((s, i) => (
            <li key={s} className="flex-1 min-w-[90px]">
              <button type="button" disabled={!can('sales_write') || move.isPending}
                onClick={() => move.mutate(s, { onSuccess: () => s === 'WON' && toast(t('Deal won — project created')) })}
                className={cx('w-full rounded-md px-2 py-2 text-[11px] font-semibold transition-colors',
                  d.stage === 'LOST' ? 'bg-ink-100 text-ink-400 dark:bg-ink-800' : i <= idx ? 'bg-brand text-white' : 'bg-ink-100 text-ink-500 hover:bg-ink-200 dark:bg-ink-800')}>
                {t(labelOf(DEAL_STAGES, s))}
              </button>
            </li>
          ))}
        </ol>
        {d.stage === 'LOST' && <p className="mt-3 text-sm text-red-600">{t('Lost')}: {d.lost_reason}</p>}
        {d.stage === 'WON' && <p className="mt-3 text-sm text-emerald-700 dark:text-emerald-400">{t('Won. The project was created from this deal; a won deal cannot be reopened.')}</p>}
      </Card>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <CardHeader title={t('Deal details')} action={<StatusBadge value={d.stage} list={DEAL_STAGES} />} />
            <div className="p-5"><DescList items={[
              [t('Account'), d.account ? <Link className="text-brand" to={`/accounts/${d.account}`}>{d.account_name}</Link> : '—'],
              [t('Contact'), d.contact ? <Link className="text-brand" to={`/contacts/${d.contact}`}>{d.contact_name}</Link> : '—'],
              [t('Value'), money(d.value)], [t('Branch'), t(labelOf(BRANCHES, d.branch))],
              [t('Owner'), d.owner_detail?.name], [t('Expected close'), date(d.expected_close)],
              [t('Source'), d.source ? t(labelOf(LEAD_SOURCES, d.source)) : '—'], [t('Campaign'), d.campaign_name],
              d.lead && [t('Lead'), <Link key="l" className="text-brand" to={`/leads/${d.lead}`}>{t('View lead')}</Link>],
              closed && [t('Closed'), date(d.closed_at)],
            ]} />
            {d.notes && <p className="mt-4 whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-4 text-sm">{d.notes}</p>}</div>
          </Card>
          {can('billing') && (
            <Card>
              <CardHeader title={t('Quotes')} />
              {(quotes.data?.results || []).length === 0 ? <Empty /> : (
                <ul className="divide-y divide-ink-100 dark:divide-ink-800">
                  {quotes.data.results.map((q) => (
                    <li key={q.id}><Link to={`/quotes/${q.id}`} className="flex items-center justify-between px-5 py-3 text-sm hover:bg-ink-50 dark:hover:bg-ink-800/50">
                      <span className="font-medium">{q.number}</span><span className="flex items-center gap-2 tabular-nums">{money(q.total)}<StatusBadge value={q.status} list={QUOTE_STATUSES} /></span></Link></li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </div>
        <div className="lg:col-span-2">
          <Timeline filter={{ deal: id }} defaults={{ deal: d.id, contact: d.contact, contact_name: d.contact_name, account: d.account, account_name: d.account_name }} />
        </div>
      </div>
      <ConfirmDialog open={confirm === 'won'} onClose={() => setConfirm(null)} variant="primary" title={t('Mark this deal as won?')} confirmLabel="Mark won"
        message={t('A project is created from this deal. This cannot be undone from here.')} loading={move.isPending}
        onConfirm={() => move.mutateAsync('WON').then(() => { toast(t('Deal won — project created')); setConfirm(null); }).catch((e) => toast(e.message, 'red'))} />
      <ConfirmDialog open={confirm === 'reopen'} onClose={() => setConfirm(null)} variant="primary" title={t('Reopen this deal?')} confirmLabel="Reopen"
        message={t('The deal goes back to Contacted and counts in the pipeline again.')} loading={move.isPending}
        onConfirm={() => move.mutateAsync('CONTACTED').then(() => setConfirm(null)).catch((e) => toast(e.message, 'red'))} />
      {confirm === 'lost' && (
        <FormModal open onClose={() => setConfirm(null)} title={t('Mark deal as lost')} path={`/deals/${d.id}/move/`} submitLabel="Save"
          initial={{ stage: 'LOST' }} invalidate={['/deals', '/dashboard']}
          fields={[{ name: 'lost_reason', label: 'Why was it lost?', required: true, span: 2, placeholder: 'Price, timing, chose competitor…' }]}
          transform={(f) => ({ ...f, stage: 'LOST' })} />
      )}
    </div>
  );
}
