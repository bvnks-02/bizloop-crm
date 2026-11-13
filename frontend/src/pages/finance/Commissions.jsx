import { Check, History, Plus, Wallet, X } from 'lucide-react';
import { useState } from 'react';
import { Button, ConfirmDialog, Field, Input, Modal, PageHeader, Select, StatusBadge, useToast } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { api } from '../../lib/api';
import { COMMISSION_BASES, COMMISSION_STATUSES, labelOf } from '../../lib/choices';
import { date, money } from '../../lib/format';
import { useAuth } from '../../lib/auth';
import { useForms } from '../../lib/forms';
import { useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Commissions() {
  const { t } = useI18n();
  const toast = useToast();
  const forms = useForms();
  const { user, can } = useAuth();
  const [editing, setEditing] = useState(null);
  const [paying, setPaying] = useState(null);
  const [approving, setApproving] = useState(null);
  const [cancelling, setCancelling] = useState(null);
  const [reason, setReason] = useState('');
  const [account, setAccount] = useState('');
  const [amount, setAmount] = useState('');
  const [history, setHistory] = useState(null);
  const [reversing, setReversing] = useState(null);
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const inv = ['/finance', '/projects'];
  const pay = useSave(() => api.post(`/finance/commissions/${paying.id}/pay/`, { money_account: account, amount }), inv);
  const reverse = useSave(({ id, payout, reason: r }) => api.post(`/finance/commissions/${id}/reverse/`, { payout, reason: r }), inv);
  const openPay = (r) => { setAmount(r.due); setPaying(r); };
  const approve = useSave((id) => api.post(`/finance/commissions/${id}/approve/`), inv);
  const cancel = useSave(({ id, reason: r }) => api.post(`/finance/commissions/${id}/cancel/`, { reason: r }), inv);
  // The CEO approves and pays; nobody approves or pays their own commission (the server enforces the same rule).
  const mayDecide = (r) => can('approve_payouts') && r.contributor !== user?.id;
  const stop = (fn) => (e) => { e.stopPropagation(); fn(); };
  return (
    <>
      <PageHeader title={t('Commissions')} subtitle={t('Contributor shares per project. Sales proposes, the CEO approves and pays; paying records an expense.')}
        actions={<Button icon={Plus} onClick={() => setEditing({})}>{t('New commission')}</Button>} />
      <DataTable path="/finance/commissions/" onRowClick={(r) => (r.status === 'PENDING' ? setEditing(r) : null)}
        filters={[{ name: 'status', label: 'Status', options: COMMISSION_STATUSES }, { name: 'contributor', label: 'Contributor', options: forms.users }]}
        columns={[
          { key: 'contributor', label: 'Contributor', render: (r) => <span><span className="block font-semibold text-ink-900 dark:text-white">{r.contributor_detail?.name}</span><span className="text-xs text-ink-500">{r.role_description}</span></span> },
          { key: 'project_name', label: 'Project' },
          { key: 'basis', label: 'Basis', hideOnMobile: true, render: (r) => (r.basis === 'FIXED' ? t('Fixed') : `${Number(r.rate)}% · ${t(labelOf(COMMISSION_BASES, r.basis))}`) },
          // Earned follows what the client has paid; each payout pays what is due now (audit B5-03).
          { key: 'earned', label: 'Earned', render: (r) => (
            <span className="tabular-nums"><span className="block font-semibold">{money(r.earned ?? r.estimated_amount)}</span>
              {Number(r.paid_to_date) > 0 && <span className="block text-xs text-ink-500">{t('Paid out')} {money(r.paid_to_date)}</span>}
              {Number(r.due) > 0 && <span className="block text-xs font-medium text-amber-700 dark:text-amber-400">{t('Due now')} {money(r.due)}</span>}
            </span>) },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge value={r.status} list={COMMISSION_STATUSES} /> },
          { key: 'actions', label: '', render: (r) => (
            <span className="flex flex-wrap items-center justify-end gap-2">
              {r.status === 'PENDING' && mayDecide(r) && <Button size="sm" variant="secondary" icon={Check} onClick={stop(() => setApproving(r))}>{t('Approve')}</Button>}
              {Number(r.due) > 0 && mayDecide(r) && <Button size="sm" variant="secondary" icon={Wallet} onClick={stop(() => openPay(r))}>{t('Pay')}</Button>}
              {r.payouts?.length > 0 && <Button size="sm" variant="ghost" icon={History} aria-label={t('Payouts')} onClick={stop(() => setHistory(r))} />}
              {!(Number(r.paid_to_date) > 0) && (r.status === 'PENDING' || (r.status === 'APPROVED' && can('approve_payouts'))) && <Button size="sm" variant="ghost" icon={X} onClick={stop(() => setCancelling(r))}>{t('Cancel')}</Button>}
              {r.status === 'APPROVED' && !can('approve_payouts') && <span className="text-xs text-ink-500">{t('Approved by')} {r.approved_by_name}</span>}
              {r.paid_at && <span className="text-xs text-ink-500">{date(r.paid_at)}</span>}
            </span>) },
        ]} />
      {editing && <FormModal open onClose={() => setEditing(null)} title={t(editing.id ? 'Edit commission' : 'New commission')}
        fields={forms.commission} initial={editing} path="/finance/commissions/" invalidate={['/finance']} />}
      {paying && (
        <Modal open onClose={() => setPaying(null)} title={`${t('Pay')} ${paying.contributor_detail?.name}`} size="sm"
          footer={<><Button variant="secondary" onClick={() => setPaying(null)}>{t('Cancel')}</Button>
            <Button loading={pay.isPending} disabled={!account || !(Number(amount) > 0)} onClick={() => pay.mutateAsync().then(() => { toast(t('Commission paid')); setPaying(null); }).catch((e) => toast(e.message, 'red'))}>{t('Pay')} {money(amount)}</Button></>}>
          <p className="mb-4 text-sm text-ink-600 dark:text-ink-300">{paying.project_name}: {t('earned so far')} {money(paying.earned)}, {t('already paid')} {money(paying.paid_to_date)}.</p>
          <div className="space-y-3">
            <Field label={t('Amount')} hint={`${t('Due now')}: ${money(paying.due)}`}><Input type="number" inputMode="decimal" min="0" step="0.01" max={paying.due} value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
            <Field label={t('Paid from')}><Select options={accounts} value={account} onChange={(e) => setAccount(e.target.value)} /></Field>
          </div>
        </Modal>
      )}
      {history && (
        <Modal open onClose={() => setHistory(null)} title={`${t('Payouts')} · ${history.contributor_detail?.name}`} size="sm">
          <ul className="divide-y divide-ink-100 dark:divide-ink-800">
            {history.payouts.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                <span><span className={`block font-medium tabular-nums ${p.voided ? 'text-ink-400 line-through' : ''}`}>{money(p.amount)}</span>
                  <span className="block text-xs text-ink-500">{date(p.date)} · {p.money_account_name}{p.voided ? ` · ${t('Reversed')}: ${p.void_reason}` : ''}</span></span>
                {!p.voided && mayDecide(history) && <Button size="sm" variant="ghost" onClick={() => setReversing({ id: history.id, payout: p.id })}>{t('Reverse')}</Button>}
              </li>
            ))}
          </ul>
        </Modal>
      )}
      <ConfirmDialog open={Boolean(reversing)} onClose={() => setReversing(null)} title={t('Reverse payout')} confirmLabel="Reverse"
        message={t('The payout and its expense are voided and the amount becomes due again. Give a reason.')} loading={reverse.isPending}
        onConfirm={() => reverse.mutateAsync({ ...reversing, reason }).then(() => { toast(t('Payout reversed')); setReversing(null); setHistory(null); setReason(''); }).catch((e) => toast(e.message, 'red'))}>
        <Input className="mt-3" value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('Reason')} />
      </ConfirmDialog>
      <ConfirmDialog open={Boolean(approving)} onClose={() => setApproving(null)} title={t('Approve commission')} confirmLabel="Approve" variant="primary"
        message={approving ? `${approving.contributor_detail?.name} · ${approving.project_name} · ${money(approving.estimated_amount)}. ${t('Once approved, its terms can no longer be edited.')}` : ''}
        loading={approve.isPending}
        onConfirm={() => approve.mutateAsync(approving.id).then(() => { toast(t('Commission approved')); setApproving(null); }).catch((e) => toast(e.message, 'red'))} />
      <ConfirmDialog open={Boolean(cancelling)} onClose={() => setCancelling(null)} title={t('Cancel commission')} confirmLabel="Cancel commission"
        message={t('The commission is kept but marked cancelled. Give a reason.')} loading={cancel.isPending}
        onConfirm={() => cancel.mutateAsync({ id: cancelling.id, reason }).then(() => { toast(t('Commission cancelled')); setCancelling(null); setReason(''); }).catch((e) => toast(e.message, 'red'))}>
        <Input className="mt-3" value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('Reason')} />
      </ConfirmDialog>
    </>
  );
}
