import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, CardHeader, ConfirmDialog, Empty, Input, Loading, PageHeader, ProgressBar, useToast } from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { FREQUENCIES, labelOf } from '../../lib/choices';
import { date, money } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { api } from '../../lib/api';
import { useList, useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Recurring() {
  const { t } = useI18n();
  const forms = useForms();
  const categories = useOptions('/finance/categories/', (c) => ({ value: c.id, label: c.name }), { kind: 'EXPENSE' });
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const recurring = useList('/finance/recurring/');
  const budgets = useList('/finance/budgets/');
  const status = useList('/finance/budgets/status/');
  const [editRec, setEditRec] = useState(null);
  const [editBudget, setEditBudget] = useState(null);
  // Due periods wait for a person to confirm they were really paid (audit B5-05).
  const toast = useToast();
  const proposals = useList('/finance/recurring-proposals/', { status: 'PENDING', page_size: 50 });
  const [confirming, setConfirming] = useState(null);
  const [skipping, setSkipping] = useState(null);
  const [reason, setReason] = useState('');
  const skip = useSave(({ id, reason: r }) => api.post(`/finance/recurring-proposals/${id}/skip/`, { reason: r }), ['/finance']);
  const statusFor = (catId) => (status.data || []).find((s) => s.category_id === catId);
  return (
    <div className="space-y-6">
      <PageHeader title={t('Recurring & budgets')} subtitle={t('When a subscription or rent falls due it waits here until you confirm it was paid. Budgets warn you before you overspend.')} />
      {proposals.data?.results?.length > 0 && (
        <Card>
          <CardHeader title={`${t('To confirm')} (${proposals.data.count})`} />
          <ul className="divide-y divide-ink-100 dark:divide-ink-800">
            {proposals.data.results.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <span><span className="block text-sm font-medium">{p.name} · <span className="tabular-nums">{money(p.amount)}</span></span>
                  <span className="text-xs text-ink-500">{date(p.due_date)} · {p.category_name} · {p.money_account_name}
                    {p.skipped_periods > 0 && ` · ${p.skipped_periods} ${t('older periods not proposed')}`}</span></span>
                <span className="flex gap-2">
                  <Button size="sm" onClick={() => setConfirming(p)}>{t('Confirm paid')}</Button>
                  <Button size="sm" variant="ghost" onClick={() => setSkipping(p)}>{t('Skip')}</Button>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('Recurring expenses')} action={<Button size="sm" icon={Plus} onClick={() => setEditRec({})}>{t('Add')}</Button>} />
          {recurring.isLoading ? <Loading /> : (recurring.data || []).length === 0 ? <Empty /> : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {recurring.data.map((r) => (
                <li key={r.id}><button type="button" onClick={() => setEditRec(r)} className="flex w-full items-center justify-between gap-3 px-5 py-3 text-start hover:bg-ink-50 dark:hover:bg-ink-800/50">
                  <span><span className="block text-sm font-medium">{r.name}</span><span className="text-xs text-ink-500">{r.category_name} · {r.money_account_name} · {t('next')} {date(r.next_date)}</span></span>
                  <span className="text-end"><span className="block text-sm font-semibold tabular-nums">{money(r.amount)}</span><Badge tone={r.is_active ? 'violet' : 'gray'}>{t(labelOf(FREQUENCIES, r.frequency))}</Badge></span>
                </button></li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <CardHeader title={t('Monthly budgets')} action={<Button size="sm" icon={Plus} onClick={() => setEditBudget({})}>{t('Add')}</Button>} />
          {budgets.isLoading ? <Loading /> : (budgets.data || []).length === 0 ? <Empty /> : (
            <ul className="space-y-5 p-5">
              {budgets.data.map((b) => {
                const s = statusFor(b.category);
                return (
                  <li key={b.id}><button type="button" onClick={() => setEditBudget(b)} className="block w-full text-start">
                    <div className="mb-1 flex justify-between text-sm"><span className="font-medium">{b.category_name}</span>
                      <span className="tabular-nums">{money(s?.spent || 0)} / {money(b.monthly_limit)}</span></div>
                    <ProgressBar value={s?.percent || 0} tone={s?.exceeded ? 'red' : 'brand'} />
                  </button></li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
      {editRec && <FormModal open onClose={() => setEditRec(null)} title={t(editRec.id ? 'Edit recurring expense' : 'New recurring expense')}
        fields={forms.recurring(categories, accounts)} initial={editRec} path="/finance/recurring/" invalidate={['/finance']} />}
      {confirming && <FormModal open onClose={() => setConfirming(null)} title={`${t('Confirm paid')} · ${confirming.name}`}
        path={`/finance/recurring-proposals/${confirming.id}/confirm/`} invalidate={['/finance']}
        initial={{ amount: confirming.amount, date: confirming.due_date, money_account: confirming.money_account }}
        fields={[{ name: 'amount', label: 'Amount', type: 'money', required: true },
          { name: 'date', label: 'Date', type: 'date', required: true },
          { name: 'money_account', label: 'Paid from', type: 'select', options: accounts, required: true }]} />}
      <ConfirmDialog open={Boolean(skipping)} onClose={() => setSkipping(null)} title={t('Skip this period')} confirmLabel="Skip"
        message={t('Nothing is recorded for this period. Give a reason.')} loading={skip.isPending}
        onConfirm={() => skip.mutateAsync({ id: skipping.id, reason }).then(() => { setSkipping(null); setReason(''); }).catch((e) => toast(e.message, 'red'))}>
        <Input className="mt-3" value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('Reason')} />
      </ConfirmDialog>
      {editBudget && <FormModal open onClose={() => setEditBudget(null)} title={t('Budget')} initial={editBudget} path="/finance/budgets/" invalidate={['/finance']}
        fields={[{ name: 'category', label: 'Category', type: 'select', options: categories, required: true },
          { name: 'monthly_limit', label: 'Monthly limit', type: 'money', required: true },
          { name: 'alert_percent', label: 'Alert at', type: 'percent', default: 80, max: 100, step: '5' }]} />}
    </div>
  );
}
