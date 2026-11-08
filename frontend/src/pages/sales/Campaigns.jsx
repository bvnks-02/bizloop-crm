import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { useAuth } from '../../lib/auth';
import { LEAD_SOURCES, labelOf } from '../../lib/choices';
import { date } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useI18n } from '../../lib/i18n';

export default function Campaigns() {
  const { t } = useI18n();
  const { can } = useAuth();
  const forms = useForms();
  const [editing, setEditing] = useState(null);
  return (
    <>
      <PageHeader title={t('Campaigns')} subtitle={t('Content and ads that bring in leads. Link ad spend to a campaign to see cost per client.')}
        actions={can('sales_write') && <Button icon={Plus} onClick={() => setEditing({})}>{t('New campaign')}</Button>} />
      <DataTable path="/campaigns/" onRowClick={can('sales_write') ? setEditing : undefined}
        filters={[{ name: 'channel', label: 'Channel', options: LEAD_SOURCES }]}
        columns={[
          { key: 'name', label: 'Name', render: (r) => <span className="font-semibold text-ink-900 dark:text-white">{r.name}</span> },
          { key: 'channel', label: 'Channel', render: (r) => <Badge tone="violet">{t(labelOf(LEAD_SOURCES, r.channel))}</Badge> },
          { key: 'dates', label: 'Dates', hideOnMobile: true, render: (r) => `${date(r.start_date)} → ${date(r.end_date)}` },
          { key: 'leads_count', label: 'Leads' },
          { key: 'won_count', label: 'Clients won' },
          { key: 'is_active', label: 'Status', render: (r) => <Badge tone={r.is_active ? 'green' : 'gray'}>{t(r.is_active ? 'Active' : 'Inactive')}</Badge> },
        ]} />
      {editing && <FormModal open onClose={() => setEditing(null)} title={t(editing.id ? 'Edit campaign' : 'New campaign')}
        fields={forms.campaign} initial={editing} path="/campaigns/" invalidate={['/campaigns']} />}
    </>
  );
}
