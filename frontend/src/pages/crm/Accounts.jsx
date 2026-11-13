import { Plus } from 'lucide-react';
import { useQuickAdd } from '../../components/QuickAdd';
import { Avatar, Badge, Button, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { useAuth } from '../../lib/auth';
import { INDUSTRIES, labelOf } from '../../lib/choices';
import { money, relative } from '../../lib/format';
import { useI18n } from '../../lib/i18n';

export default function Accounts() {
  const { t } = useI18n();
  const { can } = useAuth();
  const quickAdd = useQuickAdd();
  return (
    <>
      <PageHeader title={t('Accounts')} subtitle={t('Client companies and organisations')}
        actions={can('crm_write') && <Button icon={Plus} onClick={() => quickAdd('account')}>{t('New account')}</Button>} />
      <DataTable path="/accounts/" exportName={can('crm_write') ? 'accounts' : undefined} importable={can('crm_write')} searchPlaceholder="Search accounts…"
        rowLink={(r) => `/accounts/${r.id}`}
        filters={[
          { name: 'industry', label: 'Industry', options: INDUSTRIES },
          { name: 'isActive', label: 'Status', options: [{ value: 'true', label: 'Active' }, { value: 'false', label: 'Inactive' }] },
        ]}
        emptyAction={can('crm_write') && <Button size="sm" onClick={() => quickAdd('account')}>{t('Create your first account')}</Button>}
        columns={[
          { key: 'name', label: 'Account', render: (r) => (
            <span className="flex items-center gap-3"><Avatar name={r.name} size={30} />
              <span><span className="block font-semibold text-ink-900 dark:text-white">{r.name}</span>
                <span className="block text-xs text-ink-500">{r.city || r.email || ''}</span></span></span>) },
          { key: 'industry', label: 'Industry', hideOnMobile: true, render: (r) => (r.industry ? t(labelOf(INDUSTRIES, r.industry)) : '—') },
          { key: 'contacts_count', label: 'Contacts', hideOnMobile: true },
          can('sales') && { key: 'open_deals_value', label: 'Open deals', hideOnMobile: true, render: (r) => (r.open_deals_value ? money(r.open_deals_value, { compact: true }) : '—') },
          { key: 'last_activity', label: 'Last activity', hideOnMobile: true, render: (r) => relative(r.last_activity) },
          { key: 'isActive', label: 'Status', render: (r) => <Badge tone={r.isActive ? 'green' : 'gray'}>{t(r.isActive ? 'Active' : 'Inactive')}</Badge> },
        ]} />
    </>
  );
}
