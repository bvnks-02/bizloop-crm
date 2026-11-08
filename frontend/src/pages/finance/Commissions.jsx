import { Plus, Wallet } from 'lucide-react';
import { useState } from 'react';
import { Button, Field, Modal, PageHeader, Select, StatusBadge, useToast } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { api } from '../../lib/api';
import { COMMISSION_BASES, COMMISSION_STATUSES, labelOf } from '../../lib/choices';
import { date, money } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Commissions() {
  const { t } = useI18n();
  const toast = useToast();
  const forms = useForms();
  const [editing, setEditing] = useState(null);
  const [paying, setPaying] = useState(null);
  const [account, setAccount] = useState('');
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const pay = useSave(() => api.post(`/finance/commissions/${paying.id}/pay/`, { money_account: account }), ['/finance', '/projects']);
  return (
    <>
      <PageHeader title={t('Commissions')} subtitle={t('Contributor shares per project. Paying one records it as an expense.')}
        actions={<Button icon={Plus} onClick={() => setEditing({})}>{t('New commission')}</Button>} />
      <DataTable path="/finance/commissions/" onRowClick={(r) => (r.status === 'PAID' ? null : setEditing(r))}
        filters={[{ name: 'status', label: 'Status', options: COMMISSION_STATUSES }, { name: 'contributor', label: 'Contributor', options: forms.users }]}
        columns={[
          { key: 'contributor', label: 'Contributor', render: (r) => <span><span className="block font-semibold text-ink-900 dark:text-white">{r.contributor_detail?.name}</span><span className="text-xs text-ink-500">{r.role_description}</span></span> },
          { key: 'project_name', label: 'Project' },
          { key: 'basis', label: 'Basis', hideOnMobile: true, render: (r) => (r.basis === 'FIXED' ? t('Fixed') : `${Number(r.rate)}% · ${t(labelOf(COMMISSION_BASES, r.basis))}`) },
          { key: 'estimated_amount', label: 'Amount', render: (r) => <span className="font-semibold tabular-nums">{money(r.estimated_amount)}</span> },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge value={r.status} list={COMMISSION_STATUSES} /> },
          { key: 'pay', label: '', render: (r) => (r.status === 'APPROVED' || r.status === 'PENDING'
            ? <Button size="sm" variant="secondary" icon={Wallet} onClick={(e) => { e.stopPropagation(); setPaying(r); }}>{t('Pay')}</Button>
            : r.paid_at ? <span className="text-xs text-ink-500">{date(r.paid_at)}</span> : null) },
        ]} />
      {editing && <FormModal open onClose={() => setEditing(null)} title={t(editing.id ? 'Edit commission' : 'New commission')}
        fields={forms.commission} initial={editing} path="/finance/commissions/" invalidate={['/finance']} />}
      {paying && (
        <Modal open onClose={() => setPaying(null)} title={`${t('Pay')} ${paying.contributor_detail?.name}`} size="sm"
          footer={<><Button variant="secondary" onClick={() => setPaying(null)}>{t('Cancel')}</Button>
            <Button loading={pay.isPending} disabled={!account} onClick={() => pay.mutateAsync().then(() => { toast(t('Commission paid')); setPaying(null); }).catch((e) => toast(e.message, 'red'))}>{t('Pay')} {money(paying.estimated_amount)}</Button></>}>
          <p className="mb-4 text-sm text-ink-600 dark:text-ink-300">{paying.project_name}: {t('the amount is recalculated from the payments received so far.')}</p>
          <Field label={t('Paid from')}><Select options={accounts} value={account} onChange={(e) => setAccount(e.target.value)} /></Field>
        </Modal>
      )}
    </>
  );
}
