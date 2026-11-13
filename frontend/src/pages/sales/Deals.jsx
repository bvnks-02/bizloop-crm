import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuickAdd } from '../../components/QuickAdd';
import { Avatar, Button, cx, ErrorBox, Loading, PageHeader, Select, StatusBadge, Tabs, useToast } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { BRANCHES, DEAL_STAGES, labelOf } from '../../lib/choices';
import { date, money, sumMoney } from '../../lib/format';
import { useList, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

const OPEN = ['NEW', 'CONTACTED', 'BRIEF', 'QUOTE_SENT', 'NEGOTIATION', 'WON', 'LOST'];

function Board({ branch }) {
  const { t } = useI18n();
  const toast = useToast();
  const { can } = useAuth();
  const [drag, setDrag] = useState(null);
  const [over, setOver] = useState(null);
  const [lostFor, setLostFor] = useState(null);
  const recentClosed = new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10);
  const open = useList('/deals/', { stage__in: 'NEW,CONTACTED,BRIEF,QUOTE_SENT,NEGOTIATION', branch, page_size: 200, ordering: 'position' });
  const closed = useList('/deals/', { stage__in: 'WON,LOST', branch, closed_at__gte: recentClosed, page_size: 100 });
  const move = useSave(({ id, stage }) => api.post(`/deals/${id}/move/`, { stage }), ['/deals', '/dashboard', '/projects']);
  if (open.isLoading || closed.isLoading) return <Loading />;
  const deals = [...(open.data?.results || []), ...(closed.data?.results || [])];

  const drop = async (stage) => {
    setOver(null);
    if (!drag || drag.stage === stage || !can('sales_write')) return;
    if (stage === 'LOST') { setLostFor(drag); return; }
    try {
      await move.mutateAsync({ id: drag.id, stage });
      if (stage === 'WON') toast(t('Deal won — project created'));
    } catch (e) { toast(e.message, 'red'); }
  };

  return (
    <>
      <ErrorBox error={open.error} />
      <div className="-mx-4 overflow-x-auto px-4 pb-4 lg:-mx-8 lg:px-8">
        <div className="grid grid-flow-col auto-cols-[minmax(16rem,1fr)] gap-3 lg:auto-cols-[minmax(10.5rem,1fr)]">
          {OPEN.map((stage) => {
            const items = deals.filter((d) => d.stage === stage);
            const total = sumMoney(items.map((d) => d.value));
            return (
              <section key={stage} aria-label={t(labelOf(DEAL_STAGES, stage))}
                onDragOver={(e) => { e.preventDefault(); setOver(stage); }} onDragLeave={() => setOver(null)} onDrop={() => drop(stage)}
                className={cx('flex min-w-0 flex-col rounded-xl bg-ink-100/70 dark:bg-ink-900/60 p-2 transition-colors', over === stage && 'ring-2 ring-brand/50')}>
                <header className="flex items-center justify-between px-2 py-2">
                  <span className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-ink-600 dark:text-ink-300">
                    {t(labelOf(DEAL_STAGES, stage))} <span className="rounded-full bg-white dark:bg-ink-800 px-1.5 text-[10px]">{items.length}</span>
                  </span>
                  <span className="text-xs tabular-nums text-ink-500">{money(total, { compact: true })}</span>
                </header>
                <div className="flex min-h-[120px] flex-col gap-2">
                  {items.map((d) => (
                    <Link key={d.id} to={`/deals/${d.id}`} draggable={can('sales_write')}
                      onDragStart={() => setDrag(d)} onDragEnd={() => setDrag(null)}
                      className={cx('block rounded-lg border border-ink-200/80 dark:border-ink-800 bg-white dark:bg-ink-900 p-3 shadow-sm hover:border-brand/40', drag?.id === d.id && 'opacity-50')}>
                      <p className="text-sm font-semibold text-ink-900 dark:text-white">{d.title}</p>
                      <p className="mt-0.5 truncate text-xs text-ink-500">{d.account_name || d.contact_name || '—'}</p>
                      <div className="mt-3 flex items-center justify-between">
                        <span className="text-sm font-bold tabular-nums">{money(d.value, { compact: true })}</span>
                        <span className="flex items-center gap-1.5 text-[11px] text-ink-400">{d.expected_close && date(d.expected_close)}<Avatar name={d.owner_detail?.name} size={22} /></span>
                      </div>
                      {/* Keyboard / touch alternative to drag and drop */}
                      {can('sales_write') && !['WON', 'LOST'].includes(d.stage) && (
                        <select aria-label={t('Move to stage')} value={d.stage} onClick={(e) => e.preventDefault()}
                          onChange={(e) => { e.preventDefault(); const s = e.target.value; if (s === 'LOST') setLostFor(d); else move.mutate({ id: d.id, stage: s }); }}
                          className="mt-2 w-full rounded border border-ink-200 dark:border-ink-700 bg-transparent px-1 py-0.5 text-[11px] text-ink-500">
                          {DEAL_STAGES.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}
                        </select>
                      )}
                    </Link>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      </div>
      {lostFor && (
        <FormModal open onClose={() => setLostFor(null)} title={t('Mark deal as lost')} path={`/deals/${lostFor.id}/move/`} submitLabel="Save"
          initial={{ stage: 'LOST' }} invalidate={['/deals', '/dashboard']}
          fields={[{ name: 'stage', type: 'text', readOnly: true, label: 'Stage', show: () => false },
            { name: 'lost_reason', label: 'Why was it lost?', required: true, span: 2, placeholder: 'Price, timing, chose competitor…' }]}
          transform={(d) => ({ ...d, stage: 'LOST' })} />
      )}
    </>
  );
}

export default function Deals() {
  const { t } = useI18n();
  const { can } = useAuth();
  const quickAdd = useQuickAdd();
  const [view, setView] = useState('board');
  const [branch, setBranch] = useState('');
  return (
    <>
      <PageHeader title={t('Deals')} subtitle={t('Drag deals across stages. Won deals become projects automatically.')}
        actions={<>
          <Select options={BRANCHES} placeholder={`${t('Branch')}: ${t('All')}`} value={branch} onChange={(e) => setBranch(e.target.value)} className="w-auto" />
          <Tabs value={view} onChange={setView} tabs={[{ value: 'board', label: 'Board' }, { value: 'list', label: 'List' }]} />
          {can('sales_write') && <Button icon={Plus} onClick={() => quickAdd('deal')}>{t('New deal')}</Button>}
        </>} />
      {view === 'board' ? <Board branch={branch || undefined} /> : (
        <DataTable path="/deals/" exportName="deals" baseParams={{ branch: branch || undefined }} rowLink={(r) => `/deals/${r.id}`}
          filters={[{ name: 'stage', label: 'Stage', options: DEAL_STAGES }]}
          columns={[
            { key: 'title', label: 'Deal', render: (r) => <span><span className="block font-semibold text-ink-900 dark:text-white">{r.title}</span><span className="text-xs text-ink-500">{r.account_name}</span></span> },
            { key: 'value', label: 'Value', render: (r) => <span className="tabular-nums">{money(r.value)}</span> },
            { key: 'stage', label: 'Stage', render: (r) => <StatusBadge value={r.stage} list={DEAL_STAGES} /> },
            { key: 'owner', label: 'Owner', hideOnMobile: true, render: (r) => r.owner_detail?.name },
            { key: 'expected_close', label: 'Expected close', hideOnMobile: true, render: (r) => date(r.expected_close) },
          ]} />
      )}
    </>
  );
}
