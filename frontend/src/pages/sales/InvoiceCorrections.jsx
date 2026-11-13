import { Download, ReceiptText, Undo2 } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, CardHeader, ConfirmDialog, ErrorBox, Field, Input, Modal, useToast } from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { api, download } from '../../lib/api';
import { PAYMENT_METHODS } from '../../lib/choices';
import { date, money, today } from '../../lib/format';
import { useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

// Credit notes and refunds on an issued invoice (audit B4-06): the invoice itself is never edited.
function CreditNoteModal({ doc, onClose, invalidate }) {
  const { t } = useI18n();
  const [reason, setReason] = useState('');
  const [lines, setLines] = useState(doc.lines.map((l) => ({ ...l, pick: false })));
  const set = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const picked = lines.filter((l) => l.pick && Number(l.quantity) > 0);
  const subtotal = picked.reduce((s, l) => s + Number(l.quantity) * Number(l.unit_price), 0);
  const create = useSave(() => api.post('/credit-notes/', {
    invoice: doc.id, reason,
    lines: picked.map(({ service, description, quantity, unit_price }) => ({ service, description, quantity, unit_price })),
  }), invalidate);
  return (
    <Modal open onClose={onClose} title={t('New credit note')} size="lg"
      footer={<>
        <Button variant="secondary" onClick={onClose}>{t('Cancel')}</Button>
        <Button disabled={!reason.trim() || picked.length === 0} loading={create.isPending}
          onClick={() => create.mutateAsync().then(onClose).catch(() => {})}>{t('Save draft')}</Button>
      </>}>
      <div className="space-y-4">
        <ErrorBox error={create.error} />
        <p className="text-sm text-ink-500">{t('Pick what is credited. The credit note is saved as a draft; issuing it lowers what the client owes.')}</p>
        <Field label={t('Reason')} required><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <ul className="divide-y divide-ink-100 dark:divide-ink-800 rounded-lg border border-ink-200 dark:border-ink-700">
          {lines.map((l, i) => (
            <li key={l.id ?? i} className="grid grid-cols-[auto_1fr] items-center gap-3 p-3 sm:grid-cols-[auto_1fr_6rem_8rem]">
              <input type="checkbox" className="h-4 w-4 accent-brand" checked={l.pick} aria-label={l.description}
                onChange={(e) => set(i, { pick: e.target.checked })} />
              <span className="text-sm">{l.description}</span>
              <Input type="number" inputMode="decimal" min={0} step="0.01" max={l.quantity} value={l.quantity} disabled={!l.pick}
                aria-label={t('Qty')} onChange={(e) => set(i, { quantity: e.target.value })} className="col-start-2 sm:col-start-auto" />
              <Input type="number" inputMode="decimal" min={0} step="0.01" value={l.unit_price} disabled={!l.pick}
                aria-label={t('Unit price')} onChange={(e) => set(i, { unit_price: e.target.value })} className="col-start-2 sm:col-start-auto" />
            </li>
          ))}
        </ul>
        <p className="text-end text-sm">{t('Subtotal')} <span className="font-semibold tabular-nums">{money(subtotal)}</span>
          {Number(doc.tax_rate) > 0 && <span className="text-ink-500"> + {t('Tax')} {Number(doc.tax_rate)}%</span>}</p>
      </div>
    </Modal>
  );
}

export default function InvoiceCorrections({ doc, invalidate }) {
  const { t } = useI18n();
  const toast = useToast();
  const [creating, setCreating] = useState(false);
  const [refunding, setRefunding] = useState(false);
  const [issuing, setIssuing] = useState(null);
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const issue = useSave((id) => api.post(`/credit-notes/${id}/issue/`), invalidate);
  const remove = useSave((id) => api.del(`/credit-notes/${id}/`), invalidate);
  const canCredit = ['ISSUED', 'PARTIAL', 'PAID'].includes(doc.status) && Number(doc.net_total) > 0;
  const canRefund = Number(doc.refundable) > 0;
  if (!canCredit && doc.credit_notes.length === 0 && doc.refunds.length === 0) return null;
  return (
    <Card>
      <CardHeader title={t('Corrections')} action={<div className="flex gap-2">
        {canCredit && <Button size="sm" variant="secondary" icon={ReceiptText} onClick={() => setCreating(true)}>{t('Credit note')}</Button>}
        {canRefund && <Button size="sm" variant="secondary" icon={Undo2} onClick={() => setRefunding(true)}>{t('Refund')}</Button>}
      </div>} />
      {canRefund && <p className="px-5 pt-3 text-sm text-ink-600 dark:text-ink-300">{t('Received beyond what is owed')}: <span className="font-semibold tabular-nums">{money(doc.refundable)}</span></p>}
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {doc.credit_notes.map((n) => (
          <li key={n.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm">
            <span className="min-w-0"><span className="block font-medium">{n.number || t('Draft')} · <span className="tabular-nums">−{money(n.total)}</span></span>
              <span className="block truncate text-xs text-ink-500">{date(n.issue_date)} · {n.reason}</span></span>
            <span className="flex items-center gap-1">
              {n.status === 'DRAFT' ? <>
                <Button size="sm" onClick={() => setIssuing(n)}>{t('Issue')}</Button>
                <Button size="sm" variant="ghost" onClick={() => remove.mutateAsync(n.id).catch((e) => toast(e.message, 'red'))}>{t('Delete')}</Button>
              </> : <Badge tone="violet">{t('Issued')}</Badge>}
              <Button size="sm" variant="ghost" icon={Download} aria-label="PDF" onClick={() => download(`/credit-notes/${n.id}/pdf/`, undefined, `${n.number || `credit-note-${n.id}`}.pdf`)} />
            </span>
          </li>
        ))}
        {doc.refunds.map((r) => (
          <li key={`r${r.id}`} className="flex items-center justify-between gap-2 px-5 py-3 text-sm">
            <span><span className="block font-medium">{t('Refund')} · <span className="tabular-nums">{money(r.amount)}</span></span>
              <span className="block text-xs text-ink-500">{date(r.date)} · {r.money_account_name}</span></span>
          </li>
        ))}
      </ul>
      {creating && <CreditNoteModal doc={doc} invalidate={invalidate} onClose={() => setCreating(false)} />}
      {refunding && (
        <FormModal open onClose={() => setRefunding(false)} title={t('Refund')} path="/refunds/" invalidate={invalidate}
          initial={{ amount: doc.refundable, date: today() }}
          transform={(d) => ({ ...d, invoice: doc.id })}
          fields={[
            { name: 'amount', label: 'Amount', type: 'money', required: true },
            { name: 'date', label: 'Date', type: 'date', required: true },
            { name: 'method', label: 'Method', type: 'select', options: PAYMENT_METHODS, default: 'BANK_TRANSFER', numeric: false, placeholder: false },
            { name: 'money_account', label: 'Paid from', type: 'select', options: accounts, required: true },
            { name: 'reference', label: 'Reference', span: 2 },
          ]} />
      )}
      <ConfirmDialog open={Boolean(issuing)} onClose={() => setIssuing(null)} title={t('Issue credit note')} confirmLabel="Issue" variant="primary"
        message={t('The credit note gets its number and can no longer be changed. The client will owe less on this invoice.')}
        loading={issue.isPending}
        onConfirm={() => issue.mutateAsync(issuing.id).then(() => { setIssuing(null); toast(t('Credit note issued')); }).catch((e) => toast(e.message, 'red'))} />
    </Card>
  );
}
