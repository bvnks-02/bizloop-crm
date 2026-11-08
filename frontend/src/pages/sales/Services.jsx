import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { useAuth } from '../../lib/auth';
import { BRANCHES, labelOf } from '../../lib/choices';
import { money } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useI18n } from '../../lib/i18n';

export default function Services() {
  const { t } = useI18n();
  const { can } = useAuth();
  const forms = useForms();
  const [editing, setEditing] = useState(null);
  return (
    <>
      <PageHeader title={t('Services')} subtitle={t('Service catalog and prices used in quotes and invoices')}
        actions={can('billing') && <Button icon={Plus} onClick={() => setEditing({})}>{t('New service')}</Button>} />
      <DataTable path="/services/" onRowClick={can('billing') ? setEditing : undefined}
        filters={[{ name: 'branch', label: 'Branch', options: BRANCHES }]}
        columns={[
          { key: 'name', label: 'Service', render: (r) => <span><span className="block font-semibold text-ink-900 dark:text-white">{r.name}</span><span className="text-xs text-ink-500 line-clamp-1">{r.description}</span></span> },
          { key: 'branch', label: 'Branch', hideOnMobile: true, render: (r) => t(labelOf(BRANCHES, r.branch)) },
          { key: 'unit_price', label: 'Price', render: (r) => <span className="tabular-nums font-semibold">{money(r.unit_price)} <span className="text-xs font-normal text-ink-400">/ {r.unit}</span></span> },
          { key: 'is_active', label: 'Status', render: (r) => <Badge tone={r.is_active ? 'green' : 'gray'}>{t(r.is_active ? 'Active' : 'Inactive')}</Badge> },
        ]} />
      {editing && <FormModal open onClose={() => setEditing(null)} title={t(editing.id ? 'Edit service' : 'New service')}
        fields={forms.service} initial={editing} path="/services/" invalidate={['/services']} />}
    </>
  );
}
