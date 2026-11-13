import { Plus } from 'lucide-react';
import { useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Badge, Button, PageHeader, StatusBadge } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { INVOICE_STATUSES, QUOTE_STATUSES } from '../../lib/choices';
import { date, lateLabel, money } from '../../lib/format';
import { useI18n } from '../../lib/i18n';
import DocumentEditor from './DocumentEditor';

export default function Documents({ kind }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(params.get('new') === '1');
  const saved = useRef(false);
  const isQuote = kind === 'quotes';
  const statuses = isQuote ? QUOTE_STATUSES : INVOICE_STATUSES;
  const initial = { deal: params.get('deal') || '', account: params.get('account') || '' };
  return (
    <>
      <PageHeader title={t(isQuote ? 'Quotes' : 'Invoices')}
        subtitle={t(isQuote ? 'Proposals sent to clients' : 'Bills, payments and balances due')}
        actions={<Button icon={Plus} onClick={() => setCreating(true)}>{t(isQuote ? 'New quote' : 'New invoice')}</Button>} />
      <DataTable path={`/${kind}/`} baseParams={{ account: params.get('new') === '1' ? undefined : params.get('account') || undefined }} exportName={isQuote ? undefined : 'invoices'} rowLink={(r) => `/${kind}/${r.id}`}
        searchPlaceholder="Search number or client…" filters={[{ name: 'status', label: 'Status', options: statuses }, !isQuote && { name: 'overdue', label: 'Due', options: [{ value: '1', label: 'Overdue' }] }].filter(Boolean)}
        columns={[
          { key: 'number', label: 'Number', render: (r) => <span className="font-semibold text-ink-900 dark:text-white">{r.number || t('Draft')}</span> },
          { key: 'account_name', label: 'Client' },
          { key: 'issue_date', label: 'Date', hideOnMobile: true, render: (r) => date(r.issue_date) },
          !isQuote && { key: 'due_date', label: 'Due', hideOnMobile: true, render: (r) => (r.days_overdue > 0 ? <span className="font-medium text-red-600 dark:text-red-400">{date(r.due_date)}</span> : date(r.due_date)) },
          { key: 'total', label: 'Total', render: (r) => <span className="tabular-nums">{money(r.total)}</span> },
          !isQuote && { key: 'balance_due', label: 'Balance due', hideOnMobile: true, render: (r) => <span className="tabular-nums">{money(r.balance_due)}</span> },
          { key: 'status', label: 'Status', render: (r) => (
            <span className="flex flex-wrap items-center gap-1"><StatusBadge value={r.status} list={statuses} />
              {r.days_overdue > 0 && <Badge tone="red">{lateLabel(r.days_overdue, t)}</Badge>}</span>) },
        ].filter(Boolean)} />
      {creating && <DocumentEditor kind={kind} initial={initial}
        onClose={() => { setCreating(false); if (params.get('new') && !saved.current) setParams({}, { replace: true }); }}
        onSaved={(doc) => { saved.current = true; navigate(`/${kind}/${doc.id}`, { replace: true }); }} />}
    </>
  );
}
