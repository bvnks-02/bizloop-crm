import { Send } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import RecordActions, { BackLink } from '../../components/RecordActions';
import { Avatar, Button, Card, CardHeader, cx, DescList, Empty, ErrorBox, Field, Input, Loading, PageHeader, ProgressBar, Select, StatusBadge, Textarea, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { BRANCHES, labelOf, PRIORITIES, TASK_STATUSES } from '../../lib/choices';
import { dateTime, relative } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useItem, useList, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

function QuickUpdate({ task }) {
  const { t } = useI18n();
  const toast = useToast();
  const [status, setStatus] = useState(task.status);
  const [progress, setProgress] = useState(task.progress);
  const [blocker, setBlocker] = useState(task.blocker || '');
  const save = useSave(() => api.patch(`/tasks/${task.id}/`, { status, progress: Number(progress), blocker }), ['/tasks', '/dashboard', '/projects']);
  return (
    <Card>
      <CardHeader title={t('Update progress')} />
      <form className="space-y-4 p-5" onSubmit={(e) => { e.preventDefault(); save.mutateAsync().then(() => toast(t('Saved'))).catch(() => {}); }}>
        <ErrorBox error={save.error} />
        <Field label={t('Status')}><Select options={TASK_STATUSES} placeholder={false} value={status} onChange={(e) => setStatus(e.target.value)} /></Field>
        <Field label={`${t('Progress')} · ${progress}%`}>
          <input type="range" min="0" max="100" step="5" value={progress} onChange={(e) => setProgress(e.target.value)} className="w-full accent-brand" />
        </Field>
        {status === 'BLOCKED' && <Field label={t('Blocker')} required><Textarea rows={2} value={blocker} onChange={(e) => setBlocker(e.target.value)} /></Field>}
        <Button type="submit" className="w-full" loading={save.isPending}>{t('Save update')}</Button>
      </form>
    </Card>
  );
}

function Comments({ id }) {
  const { t } = useI18n();
  const [body, setBody] = useState('');
  const { data, isLoading } = useList(`/tasks/${id}/comments/`);
  const post = useSave(() => api.post(`/tasks/${id}/comments/`, { body }), [`/tasks/${id}`]);
  return (
    <Card>
      <CardHeader title={t('Comments')} />
      <div className="space-y-4 p-5">
        {isLoading ? <Loading /> : (data || []).length === 0 ? <p className="text-sm text-ink-400">{t('No comments yet')}</p> : data.map((c) => (
          <div key={c.id} className="flex gap-3">
            <Avatar name={c.author?.name} size={28} />
            <div><p className="text-xs"><span className="font-semibold">{c.author?.name}</span> <span className="text-ink-400">{relative(c.created_at)}</span></p>
              <p className="mt-0.5 whitespace-pre-line text-sm text-ink-700 dark:text-ink-200">{c.body}</p></div>
          </div>
        ))}
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (body.trim()) post.mutateAsync().then(() => setBody('')); }}>
          <Input value={body} onChange={(e) => setBody(e.target.value)} placeholder={t('Write a comment…')} />
          <Button type="submit" icon={Send} loading={post.isPending} aria-label={t('Send')} />
        </form>
      </div>
    </Card>
  );
}

export default function TaskDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { user, can } = useAuth();
  const forms = useForms();
  const { data: task, isLoading, error } = useItem(`/tasks/${id}/`);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Task not found')} /> : <ErrorBox error={error} />;
  const isAssignee = task.assignee === user?.id || task.reviewer === user?.id;
  const canManage = can('delivery_manage') || task.created_by === user?.id;
  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/tasks" label="Tasks" />} title={task.title}
        subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge value={task.status} list={TASK_STATUSES} /><StatusBadge value={task.priority} list={PRIORITIES} />
          {task.due_at && <span className={cx(task.is_overdue && 'font-semibold text-red-600')}>{t('Deadline')}: {dateTime(task.due_at)}</span>}</span>}
        actions={canManage ? <RecordActions item={task} path="/tasks/" fields={forms.task} title="Edit task" listUrl="/tasks" size="lg"
          canEdit={canManage} canDelete={canManage} /> : null} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card className="p-5">
            <div className="mb-5"><ProgressBar value={task.progress} tone={task.status === 'BLOCKED' ? 'red' : 'brand'} /></div>
            {task.status === 'BLOCKED' && <div className="mb-5"><ErrorBox error={{ message: `${t('Blocked')}: ${task.blocker}` }} /></div>}
            <p className="mb-5 whitespace-pre-line text-sm leading-relaxed text-ink-700 dark:text-ink-200">{task.description || t('No description')}</p>
            <DescList items={[
              [t('Assignee'), task.assignee_detail?.name], [t('Reviewer'), task.reviewer_detail?.name],
              [t('Project'), task.project ? <Link className="text-brand" to={`/projects/${task.project}`}>{task.project_name}</Link> : t('Personal')],
              [t('Branch'), t(labelOf(BRANCHES, task.branch))], [t('Created'), dateTime(task.created_at)],
              task.completed_at && [t('Completed'), dateTime(task.completed_at)],
            ]} />
            {task.links && (
              <div className="mt-5 border-t border-ink-100 dark:border-ink-800 pt-4">
                <p className="mb-2 text-xs font-semibold text-ink-500">{t('Files & links')}</p>
                <ul className="space-y-1 text-sm">{task.links.split('\n').filter(Boolean).map((l) => (
                  <li key={l}>{/^https?:\/\//.test(l) ? <a href={l} target="_blank" rel="noreferrer" className="break-all text-brand">{l}</a> : l}</li>))}</ul>
              </div>
            )}
          </Card>
          <Comments id={id} />
        </div>
        {(isAssignee || canManage) && <div><QuickUpdate key={task.updated_at} task={task} /></div>}
      </div>
    </div>
  );
}
