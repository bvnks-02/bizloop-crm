import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuickAdd } from '../../components/QuickAdd';
import TaskBoard from '../../components/TaskBoard';
import { Button, cx, PageHeader, ProgressBar, Select, StatusBadge, Tabs } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { useAuth } from '../../lib/auth';
import { BRANCHES, PRIORITIES, TASK_STATUSES } from '../../lib/choices';
import { dateTime } from '../../lib/format';
import { useOptions, userOption } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Tasks() {
  const { t } = useI18n();
  const { can, user } = useAuth();
  const quickAdd = useQuickAdd();
  const [search] = useSearchParams();
  const [view, setView] = useState(search.get('status') || search.get('overdue') ? 'list' : 'board');
  const wide = can('delivery_all') || can('delivery_manage');
  const [scope, setScope] = useState(wide ? 'all' : 'mine');
  const [assignee, setAssignee] = useState('');
  const [branch, setBranch] = useState('');
  const users = useOptions('/users/mini/', userOption);
  const params = {
    mine: scope === 'mine' ? 1 : undefined, assignee: scope === 'all' ? assignee || undefined : undefined,
    branch: branch || undefined, overdue: search.get('overdue') || undefined,
  };
  return (
    <>
      <PageHeader title={t('Tasks')} subtitle={t('Backlog → To Do → In Progress → Review → Done')}
        actions={user?.role !== 'HR' && <Button icon={Plus} onClick={() => quickAdd('task', { assignee: user?.id })}>{t('New task')}</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {wide && <Tabs value={scope} onChange={setScope} tabs={[{ value: 'mine', label: 'Mine' }, { value: 'all', label: 'Team' }]} />}
        {wide && scope === 'all' && <Select options={users} placeholder={`${t('Assignee')}: ${t('All')}`} value={assignee} onChange={(e) => setAssignee(e.target.value)} className="w-auto" />}
        <Select options={BRANCHES} placeholder={`${t('Branch')}: ${t('All')}`} value={branch} onChange={(e) => setBranch(e.target.value)} className="w-auto" />
        <Tabs value={view} onChange={setView} tabs={[{ value: 'board', label: 'Board' }, { value: 'list', label: 'List' }]} />
      </div>
      {view === 'board' ? <TaskBoard params={params} /> : (
        <DataTable path="/tasks/" exportName="tasks" baseParams={{ ...params, status: search.get('status') || undefined }} rowLink={(r) => `/tasks/${r.id}`}
          filters={[{ name: 'status', label: 'Status', options: TASK_STATUSES }, { name: 'priority', label: 'Priority', options: PRIORITIES }]}
          columns={[
            { key: 'title', label: 'Task', render: (r) => <span><span className="block font-semibold text-ink-900 dark:text-white">{r.title}</span><span className="text-xs text-ink-500">{r.project_name || t('Personal')}</span></span> },
            { key: 'assignee', label: 'Assignee', hideOnMobile: true, render: (r) => r.assignee_detail?.name },
            { key: 'priority', label: 'Priority', render: (r) => <StatusBadge value={r.priority} list={PRIORITIES} /> },
            { key: 'status', label: 'Status', render: (r) => <StatusBadge value={r.status} list={TASK_STATUSES} /> },
            { key: 'progress', label: 'Progress', hideOnMobile: true, className: 'w-32', render: (r) => <ProgressBar value={r.progress} /> },
            { key: 'due_at', label: 'Deadline', hideOnMobile: true, render: (r) => <span className={cx(r.is_overdue && 'font-semibold text-red-600')}>{dateTime(r.due_at)}</span> },
          ]} />
      )}
    </>
  );
}
