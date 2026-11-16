import { createContext, useCallback, useContext, useState } from 'react';
import { useForms } from '../lib/forms';
import { useOptions } from '../lib/hooks';
import { useI18n } from '../lib/i18n';
import { FormModal } from './ui/Form';

const QuickAddContext = createContext(() => {});

const KINDS = {
  lead: { title: 'New lead', path: '/leads/', form: 'lead', invalidate: ['/leads'] },
  deal: { title: 'New deal', path: '/deals/', form: 'deal', invalidate: ['/deals'] },
  account: { title: 'New account', path: '/accounts/', form: 'account', invalidate: ['/accounts'] },
  contact: { title: 'New contact', path: '/contacts/', form: 'contact', invalidate: ['/contacts'] },
  activity: { title: 'New activity', path: '/activities/', form: 'activity', invalidate: ['/activities'] },
  task: { title: 'New task', path: '/tasks/', form: 'task', invalidate: ['/tasks'] },
  project: { title: 'New project', path: '/projects/', form: 'project', invalidate: ['/projects'] },
};

function ExpenseFields() {
  const categories = useOptions('/finance/categories/', (c) => ({ value: c.id, label: c.name }), { kind: 'EXPENSE' });
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  return [
    { name: 'kind', type: 'select', label: 'Type', options: [{ value: 'EXPENSE', label: 'Expense' }], default: 'EXPENSE', numeric: false, placeholder: false },
    { name: 'amount', label: 'Amount', type: 'money', required: true },
    { name: 'date', label: 'Date', type: 'date', required: true },
    { name: 'money_account', label: 'Paid from', type: 'select', options: accounts, required: true },
    { name: 'category', label: 'Category', type: 'select', options: categories, required: true },
    { name: 'project', label: 'Project', type: 'remote', path: '/projects/' },
    { name: 'description', label: 'Description', span: 2 },
    { name: 'receipt', label: 'Receipt', type: 'file', accept: 'image/jpeg,image/png,image/webp,application/pdf', span: 2 },
  ];
}

function QuickAddModal({ kind, initial, onClose }) {
  const { t } = useI18n();
  const forms = useForms();
  const expense = ExpenseFields();
  if (kind === 'expense') {
    return <FormModal open title={t('New expense')} fields={expense} initial={initial} path="/finance/transactions/"
      invalidate={['/finance']} onClose={onClose} />;
  }
  const cfg = KINDS[kind];
  return <FormModal open title={t(cfg.title)} fields={forms[cfg.form]} initial={initial} path={cfg.path}
    invalidate={cfg.invalidate} onClose={onClose} size={kind === 'task' || kind === 'project' ? 'lg' : 'md'} />;
}

export function QuickAddProvider({ children }) {
  const [state, setState] = useState(null);
  const open = useCallback((kind, initial) => setState({ kind, initial }), []);
  return (
    <QuickAddContext.Provider value={open}>
      {children}
      {state && <QuickAddModal kind={state.kind} initial={state.initial} onClose={() => setState(null)} />}
    </QuickAddContext.Provider>
  );
}

export const useQuickAdd = () => useContext(QuickAddContext);
