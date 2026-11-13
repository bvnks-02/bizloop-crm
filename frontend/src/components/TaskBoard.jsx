import { AlertTriangle, MessageSquare } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import { TASK_STATUSES } from '../lib/choices';
import { relative } from '../lib/format';
import { useList, useSave } from '../lib/hooks';
import { useI18n } from '../lib/i18n';
import { Avatar, cx, ErrorBox, Loading, ProgressBar, StatusBadge, useToast } from './ui';
import { FormModal } from './ui/Form';
import { PRIORITIES } from '../lib/choices';

const COLUMNS = ['BACKLOG', 'TODO', 'IN_PROGRESS', 'REVIEW', 'BLOCKED', 'DONE'];

/* Kanban for tasks (Backlog → To Do → In Progress → Review → Done, plus Blocked). */
export default function TaskBoard({ params }) {
  const { t } = useI18n();
  const toast = useToast();
  const { data, isLoading, error } = useList('/tasks/board/', params);
  const [drag, setDrag] = useState(null);
  const [over, setOver] = useState(null);
  const [blockFor, setBlockFor] = useState(null);
  const move = useSave(({ id, status }) => api.patch(`/tasks/${id}/`, { status }), ['/tasks', '/dashboard', '/projects']);
  if (isLoading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  const drop = async (status) => {
    setOver(null);
    if (!drag || drag.status === status) return;
    if (status === 'BLOCKED') { setBlockFor(drag); return; }
    try { await move.mutateAsync({ id: drag.id, status }); } catch (e) { toast(e.message, 'red'); }
  };

  return (
    <>
      <div className="-mx-4 overflow-x-auto px-4 pb-4 lg:-mx-8 lg:px-8">
        <div className="grid grid-flow-col auto-cols-[minmax(16rem,1fr)] gap-3 lg:auto-cols-[minmax(10.5rem,1fr)]">
          {COLUMNS.map((status) => {
            const items = data?.[status] || [];
            return (
              <section key={status} onDragOver={(e) => { e.preventDefault(); setOver(status); }} onDragLeave={() => setOver(null)} onDrop={() => drop(status)}
                className={cx('flex min-w-0 flex-col rounded-xl p-2 transition-colors', status === 'BLOCKED' ? 'bg-red-50/70 dark:bg-red-950/20' : 'bg-ink-100/70 dark:bg-ink-900/60', over === status && 'ring-2 ring-brand/50')}>
                <header className="flex items-center justify-between px-2 py-2 text-xs font-bold uppercase tracking-wide text-ink-600 dark:text-ink-300">
                  <StatusBadge value={status} list={TASK_STATUSES} /> <span>{items.length}</span>
                </header>
                <div className="flex min-h-[120px] flex-col gap-2">
                  {items.map((task) => (
                    <Link key={task.id} to={`/tasks/${task.id}`} draggable onDragStart={() => setDrag(task)} onDragEnd={() => setDrag(null)}
                      className={cx('block rounded-lg border bg-white dark:bg-ink-900 p-3 shadow-sm hover:border-brand/40',
                        task.is_overdue ? 'border-red-300 dark:border-red-900' : 'border-ink-200/80 dark:border-ink-800', drag?.id === task.id && 'opacity-50')}>
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm font-semibold text-ink-900 dark:text-white">{task.title}</p>
                        <StatusBadge value={task.priority} list={PRIORITIES} />
                      </div>
                      {task.project_name && <p className="mt-0.5 truncate text-xs text-ink-500">{task.project_name}</p>}
                      {task.status === 'BLOCKED' && task.blocker && <p className="mt-2 flex gap-1 text-xs text-red-600"><AlertTriangle size={12} className="mt-0.5 shrink-0" />{task.blocker}</p>}
                      {task.status === 'IN_PROGRESS' && <div className="mt-2"><ProgressBar value={task.progress} /></div>}
                      <div className="mt-3 flex items-center justify-between text-[11px] text-ink-400">
                        <span className={cx(task.is_overdue && 'font-semibold text-red-600')}>{task.due_at ? relative(task.due_at) : ''}</span>
                        <span className="flex items-center gap-2">
                          {task.comments_count > 0 && <span className="inline-flex items-center gap-0.5"><MessageSquare size={12} />{task.comments_count}</span>}
                          <Avatar name={task.assignee_detail?.name} size={22} />
                        </span>
                      </div>
                      {/* Keyboard / touch alternative to drag and drop */}
                      {(
                        <select aria-label={t('Move to')} value={task.status} onClick={(e) => e.preventDefault()}
                          onChange={(e) => { e.preventDefault(); const to = e.target.value; if (to === 'BLOCKED') setBlockFor(task); else move.mutate({ id: task.id, status: to }, { onError: (err) => toast(err.message, 'red') }); }}
                          className="mt-2 w-full rounded border border-ink-200 bg-transparent px-1 py-0.5 text-[11px] text-ink-500 dark:border-ink-700">
                          {TASK_STATUSES.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}
                        </select>
                      )}
                    </Link>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      </div>
      {blockFor && (
        <FormModal open onClose={() => setBlockFor(null)} title={t('What is blocking this task?')} path="/tasks/" initial={{ id: blockFor.id, status: 'BLOCKED' }}
          invalidate={['/tasks', '/dashboard']} transform={(d) => ({ ...d, status: 'BLOCKED' })}
          fields={[{ name: 'blocker', label: 'Blocker', type: 'textarea', required: true, span: 2, placeholder: 'Waiting for client logo…' }]} />
      )}
    </>
  );
}
