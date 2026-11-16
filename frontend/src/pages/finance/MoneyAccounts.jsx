import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, Empty, ErrorBox, Loading, PageHeader } from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { CATEGORY_KINDS, labelOf, MONEY_ACCOUNT_KINDS } from '../../lib/choices';
import { money, sumMoney } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useList } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function MoneyAccounts() {
  const { t } = useI18n();
  const forms = useForms();
  const accounts = useList('/finance/accounts/');
  const categories = useList('/finance/categories/');
  const [editing, setEditing] = useState(null);
  const [editingCat, setEditingCat] = useState(null);
  if (accounts.isLoading) return <Loading />;
  const total = sumMoney((accounts.data || []).map((a) => a.balance));
  return (
    <div className="space-y-8">
      <PageHeader title={t('Money accounts')} subtitle={`${t('Total capital')}: ${money(total)}`}
        actions={<Button icon={Plus} onClick={() => setEditing({})}>{t('New account')}</Button>} />
      <ErrorBox error={accounts.error} />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(accounts.data || []).map((a) => (
          <Card key={a.id} className="cursor-pointer p-5 hover:border-brand/40" onClick={() => setEditing(a)}>
            <div className="flex items-start justify-between"><Badge tone="violet">{t(labelOf(MONEY_ACCOUNT_KINDS, a.kind))}</Badge>{!a.is_active && <Badge>{t('Inactive')}</Badge>}</div>
            <p className="mt-3 font-semibold">{a.name}</p>
            <p className={`mt-1 font-display text-2xl font-bold tabular-nums ${Number(a.balance) < 0 ? 'text-red-600 dark:text-red-400' : ''}`}>{money(a.balance)}</p>
            <p className="mt-1 text-xs text-ink-500">{t('Opening balance')}: {money(a.opening_balance)}</p>
          </Card>
        ))}
      </div>
      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-display text-lg font-bold">{t('Categories')}</h2>
          <Button size="sm" variant="secondary" icon={Plus} onClick={() => setEditingCat({})}>{t('New category')}</Button>
        </div>
        <Card>
          {(categories.data || []).length === 0 ? <Empty /> : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {categories.data.map((c) => (
                <li key={c.id}><button type="button" onClick={() => setEditingCat(c)} className="flex w-full items-center justify-between px-5 py-3 text-start text-sm hover:bg-ink-50 dark:hover:bg-ink-800/50">
                  <span className="font-medium">{c.name}</span>
                  <span className="flex gap-2">{c.is_acquisition && <Badge tone="amber">{t('Acquisition cost')}</Badge>}<Badge tone={c.kind === 'INCOME' ? 'green' : 'red'}>{t(labelOf(CATEGORY_KINDS, c.kind))}</Badge>{!c.is_active && <Badge>{t('Inactive')}</Badge>}</span>
                </button></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      {editing && <FormModal open onClose={() => setEditing(null)} title={t(editing.id ? 'Edit account' : 'New account')} fields={forms.moneyAccount}
        initial={editing} path="/finance/accounts/" invalidate={['/finance']} />}
      {editingCat && <FormModal open onClose={() => setEditingCat(null)} title={t(editingCat.id ? 'Edit category' : 'New category')} initial={editingCat}
        path="/finance/categories/" invalidate={['/finance']}
        fields={[{ name: 'name', label: 'Name', required: true }, { name: 'kind', label: 'Type', type: 'select', options: CATEGORY_KINDS, default: 'EXPENSE', numeric: false, placeholder: false },
          { name: 'is_acquisition', label: 'Counts as customer acquisition cost (ads, UGC)', type: 'checkbox', span: 2 },
          { name: 'is_active', label: 'Active', type: 'checkbox', default: true }]} />}
    </div>
  );
}
