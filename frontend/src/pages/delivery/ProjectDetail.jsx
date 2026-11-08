import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuickAdd } from '../../components/QuickAdd';
import RecordActions, { BackLink } from '../../components/RecordActions';
import TaskBoard from '../../components/TaskBoard';
import { Avatar, Button, Card, CardHeader, DescList, Empty, ErrorBox, IconButton, Input, Loading, PageHeader, StatusBadge } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { BRANCHES, labelOf, PROJECT_STATUSES } from '../../lib/choices';
import { date, money } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useItem, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

function Checklist({ project, editable }) {
  const { t } = useI18n();
  const [title, setTitle] = useState('');
  const key = `/projects/${project.id}`;
  const add = useSave(() => api.post('/checklist-items/', { project: project.id, title, position: project.checklist.length }), [key]);
  const toggle = useSave((item) => api.patch(`/checklist-items/${item.id}/`, { done: !item.done }), [key]);
  const remove = useSave((item) => api.del(`/checklist-items/${item.id}/`), [key]);
  const done = project.checklist.filter((i) => i.done).length;
  return (
    <Card>
      <CardHeader title={`${t('Delivery checklist')} · ${done}/${project.checklist.length}`} />
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {project.checklist.map((i) => (
          <li key={i.id} className="flex items-center gap-3 px-5 py-2.5">
            <input type="checkbox" checked={i.done} disabled={!editable} onChange={() => toggle.mutate(i)} className="h-4 w-4 rounded border-ink-300 text-brand focus:ring-brand" aria-label={i.title} />
            <span className={`flex-1 text-sm ${i.done ? 'text-ink-400 line-through' : ''}`}>{i.title}</span>
            {editable && <IconButton icon={Trash2} label={t('Delete')} onClick={() => remove.mutate(i)} />}
          </li>
        ))}
      </ul>
      {editable && (
        <form className="flex gap-2 border-t border-ink-100 dark:border-ink-800 p-3" onSubmit={(e) => { e.preventDefault(); if (title.trim()) add.mutateAsync().then(() => setTitle('')); }}>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t('Add a checklist item…')} />
          <Button type="submit" variant="secondary" icon={Plus} aria-label={t('Add')} />
        </form>
      )}
    </Card>
  );
}

function Economics({ id }) {
  const { t } = useI18n();
  const { data } = useItem(`/projects/${id}/economics/`);
  if (!data) return null;
  return (
    <Card>
      <CardHeader title={t('Project economics')} />
      <div className="p-5"><DescList items={[
        [t('Invoiced'), money(data.invoiced)], [t('Revenue received'), money(data.revenue)],
        [t('Direct expenses'), money(data.direct_expenses)], [t('Commissions'), money(data.commissions)],
        [t('Margin'), <span key="m" className={Number(data.margin) < 0 ? 'font-bold text-red-600' : 'font-bold text-emerald-600'}>{money(data.margin)}{data.margin_percent && ` (${data.margin_percent}%)`}</span>],
      ]} /></div>
    </Card>
  );
}

export default function ProjectDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can, user } = useAuth();
  const forms = useForms();
  const quickAdd = useQuickAdd();
  const { data: p, isLoading, error } = useItem(`/projects/${id}/`);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Project not found')} /> : <ErrorBox error={error} />;
  const canManage = can('delivery_manage') || p.owner === user?.id;
  const member = canManage || p.members.includes(user?.id);
  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/projects" label="Projects" />}
        title={<span className="flex items-center gap-3">{p.name}<StatusBadge value={p.status} list={PROJECT_STATUSES} /></span>}
        subtitle={[p.account_name, t(labelOf(BRANCHES, p.branch))].filter(Boolean).join(' · ')}
        actions={<RecordActions item={p} path="/projects/" fields={forms.project} title="Edit project" listUrl="/projects" size="lg"
          canEdit={canManage} canDelete={can('ceo')}>
          {member && <Button icon={Plus} onClick={() => quickAdd('task', { project: p.id, project_name: p.name, branch: p.branch })}>{t('New task')}</Button>}
        </RecordActions>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <DescList items={[
            [t('Accountable owner'), <span key="o" className="flex items-center gap-2"><Avatar name={p.owner_detail?.name} size={22} />{p.owner_detail?.name}</span>],
            [t('Client'), p.account ? <Link className="text-brand" to={`/accounts/${p.account}`}>{p.account_name}</Link> : '—'],
            [t('Start'), date(p.start_date)], [t('Due date'), date(p.due_date)],
            can('finance') && [t('Budget'), money(p.budget)], p.deal && can('sales') && [t('Deal'), <Link key="d" className="text-brand" to={`/deals/${p.deal}`}>{t('View deal')}</Link>],
            [t('Tasks'), `${p.tasks_done}/${p.tasks_total} ${t('done')}${p.tasks_blocked ? ` · ${p.tasks_blocked} ${t('blocked')}` : ''}`],
            p.delivered_at && [t('Delivered'), date(p.delivered_at)],
          ]} />
          <div className="mt-5 flex flex-wrap gap-2">{p.members_detail.map((m) => <span key={m.id} className="inline-flex items-center gap-1.5 rounded-full bg-ink-100 dark:bg-ink-800 py-0.5 pe-2.5 ps-0.5 text-xs"><Avatar name={m.name} size={20} />{m.name}</span>)}</div>
          {p.description && <p className="mt-5 whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-4 text-sm">{p.description}</p>}
          {p.postmortem && canManage && <div className="mt-5 rounded-lg bg-amber-50 dark:bg-amber-900/20 p-4 text-sm"><p className="mb-1 text-xs font-bold uppercase text-amber-700">{t('Internal post-mortem')}</p><p className="whitespace-pre-line">{p.postmortem}</p></div>}
        </Card>
        <div className="space-y-6">
          {can('finance') && <Economics id={id} />}
          <Checklist project={p} editable={member} />
        </div>
      </div>
      <TaskBoard params={{ project: id }} />
    </div>
  );
}
