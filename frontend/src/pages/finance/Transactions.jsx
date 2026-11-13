import { ArrowLeftRight, FileSpreadsheet, Paperclip, Plus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, cx, DescList, Input, Modal, PageHeader, StatusBadge, useToast } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { api, download } from '../../lib/api';
import { BRANCHES, labelOf, TX_KINDS } from '../../lib/choices';
import { date, money, today } from '../../lib/format';
import { useAuth } from '../../lib/auth';
import { useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Transactions() {
  const { t } = useI18n();
  const { can } = useAuth();
  const toast = useToast();
  const [creating, setCreating] = useState(false);
  const [transfer, setTransfer] = useState(false);
  const [viewing, setViewing] = useState(null);
  const [reason, setReason] = useState('');
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const categories = useOptions('/finance/categories/', (c) => ({ value: c.id, label: c.name, kind: c.kind }));
  const voidTx = useSave(({ id, reason: r }) => api.post(`/finance/transactions/${id}/void/`, { reason: r }), ['/finance', '/dashboard']);

  const fields = [
    { name: 'kind', label: 'Type', type: 'select', options: TX_KINDS.filter((k) => !k.value.startsWith('TRANSFER') && (can('approve_payouts') || !k.value.startsWith('CAPITAL'))), default: 'EXPENSE', numeric: false, placeholder: false },
    { name: 'amount', label: 'Amount', type: 'money', required: true },
    { name: 'date', label: 'Date', type: 'date', required: true, default: today() },
    { name: 'money_account', label: 'Account', type: 'select', options: accounts, required: true },
    { name: 'category', label: 'Category', type: 'select', options: categories.filter((c) => c.kind === 'EXPENSE'), show: (v) => v.kind === 'EXPENSE', required: true },
    { name: 'category', label: 'Category', type: 'select', options: categories.filter((c) => c.kind === 'INCOME'), show: (v) => v.kind === 'INCOME' },
    { name: 'partner', label: 'Partner / founder', show: (v) => v.kind.startsWith('CAPITAL') },
    { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'GENERAL', numeric: false, placeholder: false },
    { name: 'project', label: 'Project', type: 'remote', path: '/projects/' },
    { name: 'campaign', label: 'Campaign', type: 'remote', path: '/campaigns/', show: (v) => v.kind === 'EXPENSE', hint: 'Link ad spend to measure cost per client' },
    { name: 'description', label: 'Description', span: 2 },
    { name: 'receipt', label: 'Receipt', type: 'file', accept: 'image/jpeg,image/png,image/webp,application/pdf', span: 2 },
  ];

  return (
    <>
      <PageHeader title={t('Transactions')} subtitle={t('Every dinar in and out. Entries are voided, never deleted.')}
        actions={<>
          <Button variant="secondary" icon={FileSpreadsheet} onClick={() => download('/finance/transactions/export-xlsx/', undefined, 'bizloop-transactions.xlsx')}>Excel</Button>
          <Button variant="secondary" icon={ArrowLeftRight} onClick={() => setTransfer(true)}>{t('Transfer')}</Button>
          <Button icon={Plus} onClick={() => setCreating(true)}>{t('New entry')}</Button>
        </>} />
      <DataTable path="/finance/transactions/" exportName="transactions" onRowClick={setViewing} searchPlaceholder="Search description, partner…"
        filters={[{ name: 'kind', label: 'Type', options: TX_KINDS }, { name: 'money_account', label: 'Account', options: accounts },
          { name: 'category', label: 'Category', options: categories }, { name: 'voided', label: 'Void', options: [{ value: 'false', label: 'Active' }, { value: 'true', label: 'Void' }] }]}
        columns={[
          { key: 'date', label: 'Date', render: (r) => date(r.date) },
          { key: 'description', label: 'Description', render: (r) => (
            <span className={cx(r.voided && 'line-through opacity-60')}><span className="block font-medium text-ink-900 dark:text-white">{r.description || r.category_name || t(labelOf(TX_KINDS, r.kind))}</span>
              <span className="text-xs text-ink-500">{[r.category_name, r.project_name, r.partner].filter(Boolean).join(' · ')}{r.receipt && <Paperclip size={11} className="ms-1 inline" />}</span></span>) },
          { key: 'kind', label: 'Type', hideOnMobile: true, render: (r) => <StatusBadge value={r.kind} list={TX_KINDS} /> },
          { key: 'money_account_name', label: 'Account', hideOnMobile: true },
          { key: 'signed_amount', label: 'Amount', className: 'text-end', render: (r) => (
            <span className={cx('font-semibold tabular-nums', r.voided ? 'text-ink-400 line-through' : Number(r.signed_amount) < 0 ? 'text-red-600' : 'text-emerald-600')}>{money(r.signed_amount)}</span>) },
        ]} />
      {creating && <FormModal open onClose={() => setCreating(false)} title={t('New entry')} fields={fields} path="/finance/transactions/" invalidate={['/finance', '/dashboard']} />}
      {transfer && (
        <FormModal open onClose={() => setTransfer(false)} title={t('Transfer between accounts')} path="/finance/transactions/transfer/" invalidate={['/finance']} submitLabel="Transfer"
          fields={[
            { name: 'from_account', label: 'From', type: 'select', options: accounts, required: true },
            { name: 'to_account', label: 'To', type: 'select', options: accounts, required: true },
            { name: 'amount', label: 'Amount', type: 'money', required: true },
            { name: 'date', label: 'Date', type: 'date', default: today(), required: true },
            { name: 'description', label: 'Description', span: 2 },
          ]} />
      )}
      {viewing && (
        <Modal open onClose={() => setViewing(null)} title={`${t(labelOf(TX_KINDS, viewing.kind))} · ${money(viewing.amount)}`}
          footer={!viewing.voided && viewing.source !== 'payment' && viewing.source !== 'commission' && (
            <Button variant="danger" loading={voidTx.isPending} disabled={!reason.trim()}
              onClick={() => voidTx.mutateAsync({ id: viewing.id, reason }).then(() => { toast(t('Entry voided')); setViewing(null); setReason(''); }).catch((e) => toast(e.message, 'red'))}>{t('Void entry')}</Button>
          )}>
          <DescList items={[
            [t('Date'), date(viewing.date)], [t('Account'), viewing.money_account_name], [t('Category'), viewing.category_name],
            [t('Branch'), t(labelOf(BRANCHES, viewing.branch))], [t('Project'), viewing.project_name], [t('Campaign'), viewing.campaign_name],
            [t('Partner'), viewing.partner || '—'], [t('Source'), <Badge key="s">{viewing.source}</Badge>], [t('Recorded by'), viewing.created_by?.name],
            viewing.voided && [t('Void reason'), viewing.void_reason],
          ]} />
          {viewing.description && <p className="mt-4 text-sm">{viewing.description}</p>}
          {viewing.voice_transcript && <p className="mt-4 rounded-lg bg-ink-50 dark:bg-ink-800 p-3 text-xs italic">🎙 “{viewing.voice_transcript}”</p>}
          {viewing.receipt && <button type="button" onClick={() => download(viewing.receipt, undefined, 'receipt', { open: true })} className="mt-4 inline-flex items-center gap-1 text-sm text-brand"><Paperclip size={14} />{t('View receipt')}</button>}
          {!viewing.voided && (viewing.source === 'payment' || viewing.source === 'commission')
            ? <p className="mt-4 text-xs text-ink-500">{t('Created automatically. Void the payment or commission at its source.')}</p>
            : !viewing.voided && <Input className="mt-4" value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('Reason for voiding (required)')} />}
        </Modal>
      )}
    </>
  );
}
