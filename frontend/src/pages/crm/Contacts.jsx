import { Plus } from 'lucide-react';
import { useQuickAdd } from '../../components/QuickAdd';
import { Avatar, Badge, Button, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { useAuth } from '../../lib/auth';
import { relative } from '../../lib/format';
import { useOptions } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { Ltr } from '../../components/ui/Bidi';

export default function Contacts() {
  const { t } = useI18n();
  const { can } = useAuth();
  const quickAdd = useQuickAdd();
  const sources = useOptions('/contact-sources/', (r) => ({ value: r.id, label: r.status }));
  return (
    <>
      <PageHeader title={t('Contacts')} subtitle={t('The people you work with')}
        actions={can('crm_write') && <Button icon={Plus} onClick={() => quickAdd('contact')}>{t('New contact')}</Button>} />
      <DataTable path="/contacts/" exportName="contacts" importable={can('crm_write')} searchPlaceholder="Search name, email, phone…"
        rowLink={(r) => `/contacts/${r.id}`}
        filters={[{ name: 'source', label: 'Source', options: sources },
          { name: 'isActive', label: 'Status', options: [{ value: 'true', label: 'Active' }, { value: 'false', label: 'Inactive' }] }]}
        columns={[
          { key: 'full_name', label: 'Full name', render: (r) => (
            <span className="flex items-center gap-3"><Avatar name={r.full_name || r.email} size={30} />
              <span><span className="block font-semibold text-ink-900 dark:text-white">{r.full_name || '—'}</span>
                <span className="block text-xs text-ink-500">{r.job_title}</span></span></span>) },
          { key: 'account_name', label: 'Account', hideOnMobile: true, render: (r) => r.account_name || '—' },
          { key: 'email', label: 'Email', hideOnMobile: true, render: (r) => r.email || '—' },
          { key: 'phone', label: 'Phone', render: (r) => <Ltr>{r.phone || r.whatsapp || '—'}</Ltr> },
          { key: 'last_activity', label: 'Last activity', hideOnMobile: true, render: (r) => relative(r.last_activity) },
          { key: 'isActive', label: 'Status', hideOnMobile: true, render: (r) => <Badge tone={r.isActive ? 'green' : 'gray'}>{t(r.isActive ? 'Active' : 'Inactive')}</Badge> },
        ]} />
    </>
  );
}
