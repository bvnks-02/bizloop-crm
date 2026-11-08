import { Plus } from 'lucide-react';
import { useQuickAdd } from '../../components/QuickAdd';
import { Badge, Button, PageHeader, StatusBadge } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { useAuth } from '../../lib/auth';
import { BRANCHES, LEAD_SOURCES, LEAD_STATUSES, labelOf } from '../../lib/choices';
import { relative } from '../../lib/format';
import { useI18n } from '../../lib/i18n';

export default function Leads() {
  const { t } = useI18n();
  const { can } = useAuth();
  const quickAdd = useQuickAdd();
  return (
    <>
      <PageHeader title={t('Leads')} subtitle={t('Every inquiry from DMs, WhatsApp, forms and referrals')}
        actions={can('sales_write') && <Button icon={Plus} onClick={() => quickAdd('lead')}>{t('New lead')}</Button>} />
      <DataTable path="/leads/" exportName="leads" importable={can('sales_write')} searchPlaceholder="Search name, phone, handle…"
        rowLink={(r) => `/leads/${r.id}`}
        filters={[{ name: 'status', label: 'Status', options: LEAD_STATUSES }, { name: 'source', label: 'Source', options: LEAD_SOURCES },
          { name: 'branch', label: 'Branch', options: BRANCHES }]}
        columns={[
          { key: 'name', label: 'Lead', render: (r) => (<span><span className="block font-semibold text-ink-900 dark:text-white">{r.name}</span>
            <span className="block text-xs text-ink-500">{[r.company, r.phone || r.handle].filter(Boolean).join(' · ')}</span></span>) },
          { key: 'source', label: 'Source', render: (r) => <Badge tone="violet">{t(labelOf(LEAD_SOURCES, r.source))}</Badge> },
          { key: 'interest_name', label: 'Interested in', hideOnMobile: true, render: (r) => r.interest_name || '—' },
          { key: 'owner', label: 'Owner', hideOnMobile: true, render: (r) => r.owner_detail?.name },
          { key: 'next_follow_up', label: 'Next follow-up', hideOnMobile: true, render: (r) => relative(r.next_follow_up) },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge value={r.status} list={LEAD_STATUSES} /> },
          { key: 'created_at', label: 'Received', hideOnMobile: true, render: (r) => relative(r.created_at) },
        ]} />
    </>
  );
}
