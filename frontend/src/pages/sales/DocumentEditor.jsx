import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Button, ErrorBox, Field, IconButton, Input, Modal, Select, Textarea, useToast } from '../../components/ui';
import RemoteSelect from '../../components/ui/RemoteSelect';
import { api } from '../../lib/api';
import { centsToString, documentTotals, lineAmount, money, toInputDate, today } from '../../lib/format';
import { useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

const emptyLine = { service: '', description: '', quantity: '1', unit_price: '' };

/* Create / edit a quote or invoice with its lines. kind: "quotes" | "invoices". */
export default function DocumentEditor({ kind, initial = {}, onClose, onSaved }) {
  const { t } = useI18n();
  const toast = useToast();
  const services = useOptions('/services/', (s) => ({ value: s.id, label: s.name, price: s.unit_price }), { is_active: true });
  const [doc, setDoc] = useState({
    account: initial.account || '', contact: initial.contact || '', deal: initial.deal || '', project: initial.project || '',
    issue_date: toInputDate(initial.issue_date) || today(),
    valid_until: toInputDate(initial.valid_until), due_date: toInputDate(initial.due_date),
    discount: initial.discount || '0', tax_rate: initial.tax_rate || '0', notes: initial.notes || '',
  });
  const [lines, setLines] = useState(initial.lines?.length ? initial.lines.map((l) => ({ ...l, service: l.service || '' })) : [{ ...emptyLine }]);
  const [errors, setErrors] = useState({});
  const set = (k, v) => setDoc((d) => ({ ...d, [k]: v }));
  const setLine = (i, k, v) => setLines((ls) => ls.map((l, j) => {
    if (j !== i) return l;
    const next = { ...l, [k]: v };
    if (k === 'service' && v) {
      const s = services.find((x) => String(x.value) === String(v));
      if (s) { next.description = next.description || s.label; next.unit_price = s.price; }
    }
    return next;
  }));

  // Same rule as the server (each line rounded first), in exact cents (audit F5-04, B4-14).
  const { subtotal, tax, total } = documentTotals(lines, doc.discount, doc.tax_rate);

  const save = useSave(() => {
    const body = {
      ...doc,
      contact: doc.contact || null, deal: doc.deal || null, project: doc.project || null,
      valid_until: doc.valid_until || null, due_date: doc.due_date || null,
      lines: lines.filter((l) => l.description).map((l) => ({ service: l.service || null, description: l.description, quantity: l.quantity, unit_price: l.unit_price || '0' })),
    };
    if (kind === 'quotes') { delete body.due_date; delete body.project; } else delete body.valid_until;
    return initial.id ? api.patch(`/${kind}/${initial.id}/`, body) : api.post(`/${kind}/`, body);
  }, [`/${kind}`, '/deals']);

  const submit = async (e) => {
    e.preventDefault();
    setErrors({});
    try {
      const saved = await save.mutateAsync();
      toast(t('Saved'));
      onSaved?.(saved);
      onClose();
    } catch (err) { setErrors(err.fieldErrors?.() || {}); }
  };

  return (
    <Modal open onClose={onClose} size="xl" title={t(initial.id ? 'Edit' : kind === 'quotes' ? 'New quote' : 'New invoice')}
      footer={<><Button variant="secondary" onClick={onClose}>{t('Cancel')}</Button><Button type="submit" form="doc-form" loading={save.isPending}>{t('Save')}</Button></>}>
      <form id="doc-form" onSubmit={submit} className="space-y-5">
        <ErrorBox error={save.error} />
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label={t('Account')} required error={errors.account}>
            <RemoteSelect path="/accounts/" value={doc.account} onChange={(v) => set('account', v)} initialLabel={initial.account_name} />
          </Field>
          <Field label={t('Contact')} error={errors.contact}>
            <RemoteSelect path="/contacts/" params={doc.account ? { account: doc.account } : undefined} value={doc.contact}
              labelOf={(c) => c.full_name || c.email} onChange={(v) => set('contact', v)} initialLabel={initial.contact_name} />
          </Field>
          <Field label={t('Issue date')} error={errors.issue_date}><Input type="date" value={doc.issue_date} onChange={(e) => set('issue_date', e.target.value)} /></Field>
          {kind === 'quotes'
            ? <Field label={t('Valid until')}><Input type="date" value={doc.valid_until} onChange={(e) => set('valid_until', e.target.value)} /></Field>
            : <Field label={t('Due date')}><Input type="date" value={doc.due_date} onChange={(e) => set('due_date', e.target.value)} /></Field>}
          {kind === 'invoices' && (
            <Field label={t('Project')}><RemoteSelect path="/projects/" value={doc.project} onChange={(v) => set('project', v)} initialLabel={initial.project_name} /></Field>
          )}
        </div>

        <div>
          <p className="mb-2 text-xs font-semibold text-ink-600 dark:text-ink-300">{t('Lines')}</p>
          {errors.lines && <p className="mb-2 text-xs text-red-600">{JSON.stringify(errors.lines)}</p>}
          <div className="space-y-2">
            {lines.map((l, i) => (
              <div key={i} className="grid grid-cols-12 gap-2 rounded-lg border border-ink-100 dark:border-ink-800 p-2 sm:border-0 sm:p-0">
                <Select className="col-span-12 sm:col-span-3" options={services} placeholder={t('Service')} value={l.service} onChange={(e) => setLine(i, 'service', e.target.value)} />
                <Input className="col-span-12 sm:col-span-4" placeholder={t('Description')} value={l.description} onChange={(e) => setLine(i, 'description', e.target.value)} />
                <Input className="col-span-3 sm:col-span-1" type="number" min="0.01" step="0.01" aria-label={t('Qty')} value={l.quantity} onChange={(e) => setLine(i, 'quantity', e.target.value)} />
                <Input className="col-span-5 sm:col-span-2" type="number" min="0" step="0.01" aria-label={t('Unit price')} placeholder="DA" value={l.unit_price} onChange={(e) => setLine(i, 'unit_price', e.target.value)} />
                <span className="col-span-3 flex items-center justify-end text-sm tabular-nums sm:col-span-1">{money(centsToString(lineAmount(l.quantity, l.unit_price)))}</span>
                <IconButton className="col-span-1" icon={Trash2} label={t('Remove line')} onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))} disabled={lines.length === 1} />
              </div>
            ))}
          </div>
          <Button size="sm" variant="ghost" icon={Plus} className="mt-2" onClick={() => setLines((ls) => [...ls, { ...emptyLine }])}>{t('Add line')}</Button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('Notes / payment terms')}><Textarea rows={4} value={doc.notes} onChange={(e) => set('notes', e.target.value)} /></Field>
          <div className="space-y-3 rounded-xl bg-ink-50 dark:bg-ink-800/60 p-4 text-sm">
            <div className="flex justify-between"><span>{t('Subtotal')}</span><span className="tabular-nums">{money(subtotal)}</span></div>
            <div className="flex items-center justify-between gap-3"><span>{t('Discount')}</span>
              <Input type="number" min="0" step="0.01" className="w-36 text-end" value={doc.discount} onChange={(e) => set('discount', e.target.value)} /></div>
            <div className="flex items-center justify-between gap-3"><span>{t('Tax')} %</span>
              <Input type="number" min="0" max="100" step="0.01" className="w-36 text-end" value={doc.tax_rate} onChange={(e) => set('tax_rate', e.target.value)} /></div>
            <div className="flex justify-between text-ink-500"><span>{t('Tax')}</span><span className="tabular-nums">{money(tax)}</span></div>
            <div className="flex justify-between border-t border-ink-200 dark:border-ink-700 pt-3 text-base font-bold"><span>{t('Total')}</span><span className="tabular-nums">{money(total)}</span></div>
          </div>
        </div>
      </form>
    </Modal>
  );
}
