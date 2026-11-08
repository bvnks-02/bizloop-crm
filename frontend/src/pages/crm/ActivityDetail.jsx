import { CheckCircle2 } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import RecordActions, { BackLink } from '../../components/RecordActions';
import { Badge, Button, Card, DescList, Empty, ErrorBox, Loading, PageHeader } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { ACTIVITY_TYPES, labelOf } from '../../lib/choices';
import { dateTime } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useItem, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function ActivityDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can, user } = useAuth();
  const forms = useForms();
  const { data: a, isLoading, error } = useItem(`/activities/${id}/`);
  const done = useSave(() => api.patch(`/activities/${id}/`, { is_done: true }), ['/activities', '/dashboard']);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Activity not found')} /> : <ErrorBox error={error} />;
  const mine = a.createdBy?.id === user?.id;
  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/activities" label="Activities" />} title={a.title || t(labelOf(ACTIVITY_TYPES, a.type))}
        subtitle={dateTime(a.occurred_at)}
        actions={<RecordActions item={a} path="/activities/" fields={forms.activity} title="Edit activity" listUrl="/activities"
          canEdit={mine || can('crm_write')} canDelete={can('ceo')}>
          {a.due_at && !a.is_done && <Button variant="secondary" icon={CheckCircle2} loading={done.isPending} onClick={() => done.mutate()}>{t('Mark follow-up done')}</Button>}
        </RecordActions>} />
      <Card className="p-6">
        <div className="mb-5 flex flex-wrap gap-2">
          <Badge tone="violet">{t(labelOf(ACTIVITY_TYPES, a.type))}</Badge>
          {a.status_name && <Badge>{a.status_name}</Badge>}
          {a.due_at && <Badge tone={a.is_done ? 'green' : 'amber'}>{t('Follow-up')} {dateTime(a.due_at)}{a.is_done && ' ✓'}</Badge>}
        </div>
        <p className="mb-6 whitespace-pre-line text-sm leading-relaxed text-ink-700 dark:text-ink-200">{a.description || '—'}</p>
        <DescList items={[
          [t('Contact'), a.contact ? <Link className="text-brand" to={`/contacts/${a.contact}`}>{a.contact_name}</Link> : '—'],
          [t('Account'), a.account ? <Link className="text-brand" to={`/accounts/${a.account}`}>{a.account_name}</Link> : '—'],
          a.deal && [t('Deal'), <Link key="d" className="text-brand" to={`/deals/${a.deal}`}>{a.deal_title}</Link>],
          a.lead && [t('Lead'), <Link key="l" className="text-brand" to={`/leads/${a.lead}`}>{a.lead_name}</Link>],
          [t('Duration'), a.duration_minutes ? `${a.duration_minutes} min` : '—'],
          [t('Created by'), a.createdBy?.name],
        ]} />
      </Card>
    </div>
  );
}
