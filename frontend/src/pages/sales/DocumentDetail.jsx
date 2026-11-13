import { Ban, Download, FileOutput, Pencil, Send, Trash2, Wallet } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { BackLink } from '../../components/RecordActions';
import { Badge, Button, Card, CardHeader, ConfirmDialog, DescList, Empty, ErrorBox, Input, Loading, PageHeader, StatusBadge, useToast } from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { api, download } from '../../lib/api';
import { INVOICE_STATUSES, PAYMENT_METHODS, QUOTE_STATUSES, labelOf } from '../../lib/choices';
import { date, lateLabel, money, today } from '../../lib/format';
import { useItem, useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import DocumentEditor from './DocumentEditor';
import InvoiceCorrections from './InvoiceCorrections';

export default function DocumentDetail({ kind }) {
  const { id } = useParams();
  const { t } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const isQuote = kind === 'quotes';
  const [editing, setEditing] = useState(false);
  const [paying, setPaying] = useState(false);
  const [voidPay, setVoidPay] = useState(null);
  const [voidReason, setVoidReason] = useState('');
  const [confirm, setConfirm] = useState(null); // 'issue' | 'void' | 'delete'
  const [docReason, setDocReason] = useState('');
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const { data: doc, isLoading, error } = useItem(`/${kind}/${id}/`);
  const inv = [`/${kind}`, '/finance', '/deals', '/dashboard'];
  const setStatus = useSave((status) => api.patch(`/${kind}/${id}/`, { status }), inv);
  const toInvoice = useSave(() => api.post(`/quotes/${id}/to-invoice/`), ['/quotes', '/invoices']);
  const issueInvoice = useSave(() => api.post(`/invoices/${id}/issue/`), inv);
  const voidInvoice = useSave((reason) => api.post(`/invoices/${id}/void/`, { reason }), inv);
  const deleteDoc = useSave(() => api.del(`/${kind}/${id}/`), inv);
  const voidPayment = useSave(({ pid, reason }) => api.post(`/payments/${pid}/void/`, { reason }), inv);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Not found')} /> : <ErrorBox error={error} />;
  const statuses = isQuote ? QUOTE_STATUSES : INVOICE_STATUSES;
  const run = (p, msg) => p.then(() => msg && toast(t(msg))).catch((e) => toast(e.message, 'red'));

  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to={`/${kind}`} label={isQuote ? 'Quotes' : 'Invoices'} />}
        title={<span className="flex items-center gap-3">{doc.number || t('Draft')}<StatusBadge value={doc.status} list={statuses} />{doc.days_overdue > 0 && <Badge tone="red">{lateLabel(doc.days_overdue, t)}</Badge>}</span>}
        subtitle={doc.account_name}
        actions={<>
          <Button variant="secondary" icon={Download} onClick={() => download(`/${kind}/${id}/pdf/`, undefined, `${doc.number || `draft-${doc.id}`}.pdf`)}>PDF</Button>
          {doc.status === 'DRAFT' && <Button variant="secondary" icon={Pencil} onClick={() => setEditing(true)}>{t('Edit')}</Button>}
          {isQuote && doc.status === 'DRAFT' && <Button icon={Send} onClick={() => run(setStatus.mutateAsync('SENT'), 'Marked as sent')}>{t('Mark as sent')}</Button>}
          {isQuote && ['SENT', 'ACCEPTED'].includes(doc.status) && (
            <Button icon={FileOutput} loading={toInvoice.isPending} onClick={() => toInvoice.mutateAsync().then((i) => navigate(`/invoices/${i.id}`)).catch((e) => toast(e.message, 'red'))}>{t('Convert to invoice')}</Button>
          )}
          {isQuote && doc.status === 'SENT' && <Button variant="ghost" onClick={() => run(setStatus.mutateAsync('REJECTED'))}>{t('Rejected')}</Button>}
          {!isQuote && doc.status === 'DRAFT' && <Button icon={Send} onClick={() => setConfirm('issue')}>{t('Issue invoice')}</Button>}
          {!isQuote && ['ISSUED', 'PARTIAL'].includes(doc.status) && <Button icon={Wallet} onClick={() => setPaying(true)}>{t('Record payment')}</Button>}
          {!isQuote && ['ISSUED', 'PARTIAL'].includes(doc.status) && <Button variant="ghost" icon={Ban} onClick={() => setConfirm('void')}>{t('Void')}</Button>}
          {doc.status === 'DRAFT' && <Button variant="ghost" icon={Trash2} onClick={() => setConfirm('delete')}>{t('Delete draft')}</Button>}
        </>} />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2 overflow-hidden">
          {/* Phones: stacked lines and totals, so nothing hides behind a sideways scroll (UI baseline). */}
          <div className="sm:hidden">
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {doc.lines.map((l, i) => (
                <li key={i} className="px-4 py-3 text-sm"><p className="font-medium">{l.description}</p>
                  <p className="mt-1 flex justify-between gap-3 tabular-nums text-ink-500"><span>{Number(l.quantity)} × {money(l.unit_price)}</span><span className="font-medium text-ink-900 dark:text-white">{money(l.amount)}</span></p></li>
              ))}
            </ul>
            <dl className="space-y-1 border-t border-ink-100 px-4 py-3 text-sm tabular-nums dark:border-ink-800">
              {[[t('Subtotal'), money(doc.subtotal)],
                Number(doc.discount) > 0 && [t('Discount'), `−${money(doc.discount)}`],
                Number(doc.tax_rate) > 0 && [`${t('Tax')} ${Number(doc.tax_rate)}%`, money(doc.tax_amount)],
                [t('Total'), money(doc.total), 'font-bold'],
                !isQuote && Number(doc.amount_credited) > 0 && [t('Credited'), `−${money(doc.amount_credited)}`],
                !isQuote && [t('Balance due'), money(doc.balance_due), 'font-bold text-brand']].filter(Boolean).map(([k, v, c]) => (
                <div key={k} className="flex justify-between gap-3"><dt className="text-ink-500">{k}</dt><dd className={c}>{v}</dd></div>
              ))}
            </dl>
          </div>
          <table className="hidden w-full text-sm sm:table">
            <thead className="bg-ink-50 dark:bg-ink-800/50 text-[11px] uppercase tracking-wide text-ink-500">
              <tr><th className="px-4 py-2.5 text-start">{t('Description')}</th><th className="px-4 py-2.5 text-end">{t('Qty')}</th>
                <th className="px-4 py-2.5 text-end">{t('Unit price')}</th><th className="px-4 py-2.5 text-end">{t('Amount')}</th></tr>
            </thead>
            <tbody className="divide-y divide-ink-100 dark:divide-ink-800">
              {doc.lines.map((l, i) => (
                <tr key={i}><td className="px-4 py-3">{l.description}</td><td className="px-4 py-3 text-end tabular-nums">{Number(l.quantity)}</td>
                  <td className="px-4 py-3 text-end tabular-nums">{money(l.unit_price)}</td><td className="px-4 py-3 text-end tabular-nums">{money(l.amount)}</td></tr>
              ))}
            </tbody>
            <tfoot className="text-sm">
              <tr><td colSpan={3} className="px-4 pt-4 text-end text-ink-500">{t('Subtotal')}</td><td className="px-4 pt-4 text-end tabular-nums">{money(doc.subtotal)}</td></tr>
              {Number(doc.discount) > 0 && <tr><td colSpan={3} className="px-4 pt-1 text-end text-ink-500">{t('Discount')}</td><td className="px-4 pt-1 text-end tabular-nums">−{money(doc.discount)}</td></tr>}
              {Number(doc.tax_rate) > 0 && <tr><td colSpan={3} className="px-4 pt-1 text-end text-ink-500">{t('Tax')} {Number(doc.tax_rate)}%</td><td className="px-4 pt-1 text-end tabular-nums">{money(doc.tax_amount)}</td></tr>}
              <tr><td colSpan={3} className="px-4 py-3 text-end font-bold">{t('Total')}</td><td className="px-4 py-3 text-end text-base font-bold tabular-nums">{money(doc.total)}</td></tr>
              {!isQuote && Number(doc.amount_credited) > 0 && <tr><td colSpan={3} className="px-4 pt-1 text-end text-ink-500">{t('Credited')}</td><td className="px-4 pt-1 text-end tabular-nums">−{money(doc.amount_credited)}</td></tr>}
              {!isQuote && <tr className="bg-ink-50 dark:bg-ink-800/50"><td colSpan={3} className="px-4 py-3 text-end font-semibold">{t('Balance due')}</td><td className="px-4 py-3 text-end font-bold tabular-nums text-brand">{money(doc.balance_due)}</td></tr>}
            </tfoot>
          </table>
        </Card>
        <div className="space-y-6">
          <Card className="p-5">
            <DescList items={[
              [t('Client'), <Link key="a" to={`/accounts/${doc.account}`} className="text-brand">{doc.account_name}</Link>],
              [t('Contact'), doc.contact_name], [t('Issue date'), date(doc.issue_date)],
              isQuote ? [t('Valid until'), date(doc.valid_until)] : [t('Due date'), doc.days_overdue > 0 ? <span key="due" className="font-medium text-red-600 dark:text-red-400">{date(doc.due_date)}</span> : date(doc.due_date)],
              doc.deal && [t('Deal'), <Link key="d" to={`/deals/${doc.deal}`} className="text-brand">{t('View deal')}</Link>],
              doc.project && [t('Project'), <Link key="p" to={`/projects/${doc.project}`} className="text-brand">{doc.project_name}</Link>],
            ]} />
            {doc.notes && <p className="mt-4 whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-4 text-sm">{doc.notes}</p>}
          </Card>
          {!isQuote && <InvoiceCorrections doc={doc} invalidate={inv} />}
          {!isQuote && (
            <Card>
              <CardHeader title={`${t('Payments')} · ${money(doc.amount_paid)}`} />
              {doc.payments.length === 0 ? <Empty title={t('No payments yet')} /> : (
                <ul className="divide-y divide-ink-100 dark:divide-ink-800">
                  {doc.payments.map((p) => (
                    <li key={p.id} className="flex items-center justify-between gap-2 px-5 py-3 text-sm">
                      <span><span className="block font-medium tabular-nums">{money(p.amount)}</span>
                        <span className="block text-xs text-ink-500">{date(p.date)} · {t(labelOf(PAYMENT_METHODS, p.method))} · {p.money_account_name}</span></span>
                      {p.voided ? <Badge tone="gray">{t('Void')}</Badge> : <Button size="sm" variant="ghost" onClick={() => setVoidPay(p)}>{t('Void')}</Button>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </div>
      </div>

      {editing && <DocumentEditor kind={kind} initial={doc} onClose={() => setEditing(false)} />}
      {paying && (
        <FormModal open onClose={() => setPaying(false)} title={t('Record payment')} path="/payments/" invalidate={inv}
          initial={{ amount: doc.balance_due, date: today() }}
          transform={(d) => ({ ...d, invoice: doc.id })}
          fields={[
            { name: 'amount', label: 'Amount', type: 'money', required: true },
            { name: 'date', label: 'Date', type: 'date', required: true },
            { name: 'method', label: 'Method', type: 'select', options: PAYMENT_METHODS, default: 'CASH', numeric: false, placeholder: false },
            { name: 'money_account', label: 'Received into', type: 'select', options: accounts, required: true },
            { name: 'reference', label: 'Reference', span: 2, placeholder: 'Transfer ID, cheque number…' },
          ]} />
      )}
      <ConfirmDialog open={Boolean(voidPay)} onClose={() => setVoidPay(null)} title={t('Void payment')} confirmLabel="Void"
        message={t('The payment and its income entry are kept but marked void. Give a reason.')} loading={voidPayment.isPending}
        onConfirm={() => run(voidPayment.mutateAsync({ pid: voidPay.id, reason: voidReason }), 'Payment voided').then(() => { setVoidPay(null); setVoidReason(''); })}>
        <Input className="mt-3" value={voidReason} onChange={(e) => setVoidReason(e.target.value)} placeholder={t('Reason')} />
      </ConfirmDialog>
      <ConfirmDialog open={confirm === 'issue'} onClose={() => setConfirm(null)} title={t('Issue invoice')} confirmLabel="Issue invoice" variant="primary"
        message={t('Once issued, the client, lines and amounts can no longer be changed. Corrections need a credit note or a void.')}
        loading={issueInvoice.isPending}
        onConfirm={() => run(issueInvoice.mutateAsync(), 'Invoice issued').then(() => setConfirm(null))} />
      <ConfirmDialog open={confirm === 'void'} onClose={() => setConfirm(null)} title={t('Void invoice')} confirmLabel="Void"
        message={t('The invoice is kept but marked void and can no longer be paid. Give a reason.')} loading={voidInvoice.isPending}
        onConfirm={() => run(voidInvoice.mutateAsync(docReason), 'Invoice voided').then(() => { setConfirm(null); setDocReason(''); })}>
        <Input className="mt-3" value={docReason} onChange={(e) => setDocReason(e.target.value)} placeholder={t('Reason')} />
      </ConfirmDialog>
      <ConfirmDialog open={confirm === 'delete'} onClose={() => setConfirm(null)} title={t('Delete draft')} confirmLabel="Delete"
        message={t('This draft will be deleted. This cannot be undone.')} loading={deleteDoc.isPending}
        onConfirm={() => deleteDoc.mutateAsync().then(() => navigate(`/${kind}`)).catch((e) => toast(e.message, 'red'))} />
    </div>
  );
}
