import { Plus } from 'lucide-react';
import { useQuickAdd } from '../../components/QuickAdd';
import { Badge, Button, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { ACTIVITY_TYPES, labelOf } from '../../lib/choices';
import { dateTime, relative } from '../../lib/format';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';

export default function Activities() {
  const { t } = useI18n();
  const quickAdd = useQuickAdd();
  const { can } = useAuth();
  return (
    <>
      <PageHeader title={t('Activities')} subtitle={t('Every call, meeting, message and note')}
        actions={can('crm_write') && <Button icon={Plus} onClick={() => quickAdd('activity')}>{t('New activity')}</Button>} />
      <DataTable path="/activities/" exportName="activities" searchPlaceholder="Search activities…" rowLink={(r) => `/activities/${r.id}`}
        filters={[{ name: 'type', label: 'Type', options: ACTIVITY_TYPES },
          { name: 'is_done', label: 'Follow-up', options: [{ value: 'false', label: 'Open' }, { value: 'true', label: 'Done' }] }]}
        columns={[
          { key: 'type', label: 'Type', render: (r) => <Badge tone="violet">{t(labelOf(ACTIVITY_TYPES, r.type))}</Badge> },
          { key: 'title', label: 'Activity', render: (r) => (
            <span><span className="block font-medium text-ink-900 dark:text-white">{r.title || (r.description || '').slice(0, 60)}</span>
              {r.due_at && !r.is_done && <span className="text-xs text-amber-700">{t('Follow-up')} {relative(r.due_at)}</span>}</span>) },
          { key: 'contact_name', label: 'Contact', hideOnMobile: true, render: (r) => r.contact_name || r.account_name || '—' },
          { key: 'createdBy', label: 'By', hideOnMobile: true, render: (r) => r.createdBy?.name || '—' },
          { key: 'occurred_at', label: 'Date', render: (r) => dateTime(r.occurred_at) },
        ]} />
    </>
  );
}
