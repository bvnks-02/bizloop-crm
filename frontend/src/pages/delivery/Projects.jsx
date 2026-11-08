import { Plus } from 'lucide-react';
import { useQuickAdd } from '../../components/QuickAdd';
import { Avatar, Button, cx, PageHeader, ProgressBar, StatusBadge } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { useAuth } from '../../lib/auth';
import { BRANCHES, labelOf, PROJECT_STATUSES } from '../../lib/choices';
import { date } from '../../lib/format';
import { useI18n } from '../../lib/i18n';

export default function Projects() {
  const { t } = useI18n();
  const { can } = useAuth();
  const quickAdd = useQuickAdd();
  const late = (p) => p.due_date && !['DELIVERED', 'CANCELLED'].includes(p.status) && new Date(p.due_date) < new Date();
  return (
    <>
      <PageHeader title={t('Projects')} subtitle={t('Client delivery — one accountable owner per project')}
        actions={can('delivery_manage') && <Button icon={Plus} onClick={() => quickAdd('project')}>{t('New project')}</Button>} />
      <DataTable path="/projects/" exportName="projects" rowLink={(r) => `/projects/${r.id}`}
        filters={[{ name: 'status', label: 'Status', options: PROJECT_STATUSES }, { name: 'branch', label: 'Branch', options: BRANCHES }]}
        columns={[
          { key: 'name', label: 'Project', render: (r) => <span><span className="block font-semibold text-ink-900 dark:text-white">{r.name}</span><span className="text-xs text-ink-500">{r.account_name || t(labelOf(BRANCHES, r.branch))}</span></span> },
          { key: 'owner', label: 'Owner', hideOnMobile: true, render: (r) => <span className="flex items-center gap-2"><Avatar name={r.owner_detail?.name} size={24} />{r.owner_detail?.name}</span> },
          { key: 'progress', label: 'Tasks', className: 'w-40', render: (r) => (
            <span className="block"><ProgressBar value={r.tasks_total ? (r.tasks_done * 100) / r.tasks_total : 0} />
              <span className="mt-1 block text-[11px] text-ink-500">{r.tasks_done}/{r.tasks_total}{r.tasks_blocked > 0 && <span className="text-red-600"> · {r.tasks_blocked} {t('blocked')}</span>}</span></span>) },
          { key: 'due_date', label: 'Due date', hideOnMobile: true, render: (r) => <span className={cx(late(r) && 'font-semibold text-red-600')}>{date(r.due_date)}</span> },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge value={r.status} list={PROJECT_STATUSES} /> },
        ]} />
    </>
  );
}
