import { Bell, CalendarDays, Mail, MessageCircle, Phone, StickyNote, Users } from 'lucide-react';
import { Link } from 'react-router-dom';
import { ACTIVITY_TYPES, labelOf } from '../lib/choices';
import { dateTime, relative } from '../lib/format';
import { useList } from '../lib/hooks';
import { useI18n } from '../lib/i18n';
import { useAuth } from '../lib/auth';
import { useQuickAdd } from './QuickAdd';
import { Badge, Button, Card, CardHeader, Empty, Loading } from './ui';

const ICON = { CALL: Phone, EMAIL: Mail, MEETING: Users, NOTE: StickyNote, WHATSAPP: MessageCircle, FOLLOW_UP: Bell };

/* Activity timeline for any record: pass the filter (contact, account, deal, lead) and defaults for new activities. */
export default function Timeline({ filter, defaults, title = 'Activity timeline' }) {
  const { t } = useI18n();
  const quickAdd = useQuickAdd();
  const { can } = useAuth();
  const { data, isLoading } = useList('/activities/', { ...filter, page_size: 50 });
  const rows = data?.results || [];
  return (
    <Card>
      <CardHeader title={t(title)} action={can('crm_write') && <Button size="sm" variant="secondary" onClick={() => quickAdd('activity', defaults)}>{t('Add activity')}</Button>} />
      {isLoading ? <Loading /> : rows.length === 0 ? <Empty /> : (
        <ol className="relative space-y-5 px-5 py-5 before:absolute before:inset-y-6 before:start-[34px] before:w-px before:bg-ink-100 dark:before:bg-ink-800">
          {rows.map((a) => {
            const Icon = ICON[a.type] || CalendarDays;
            return (
              <li key={a.id} className="relative flex gap-4">
                <span className="z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand/10 text-brand ring-4 ring-white dark:ring-ink-900"><Icon size={14} /></span>
                <Link to={`/activities/${a.id}`} className="min-w-0 flex-1 rounded-lg hover:bg-ink-50 dark:hover:bg-ink-800/60 -m-1 p-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-ink-900 dark:text-white">{a.title || t(labelOf(ACTIVITY_TYPES, a.type))}</span>
                    {a.due_at && !a.is_done && <Badge tone="amber">{t('Follow-up')} {relative(a.due_at)}</Badge>}
                    {a.status_name && <Badge>{a.status_name}</Badge>}
                  </div>
                  {a.description && <p className="mt-0.5 line-clamp-2 text-sm text-ink-600 dark:text-ink-300">{a.description}</p>}
                  <p className="mt-1 text-xs text-ink-400">{dateTime(a.occurred_at)}{a.createdBy && ` · ${a.createdBy.name}`}{a.contact_name && ` · ${a.contact_name}`}</p>
                </Link>
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}
