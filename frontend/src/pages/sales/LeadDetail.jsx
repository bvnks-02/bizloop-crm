import { ArrowRightCircle, MessageCircle } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import RecordActions, { BackLink } from '../../components/RecordActions';
import Timeline from '../../components/Timeline';
import { Badge, Button, Card, CardHeader, DescList, Empty, ErrorBox, Loading, PageHeader, StatusBadge, useToast } from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { useAuth } from '../../lib/auth';
import { BRANCHES, LEAD_SOURCES, LEAD_STATUSES, labelOf } from '../../lib/choices';
import { dateTime, relative } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useItem } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { Ltr } from '../../components/ui/Bidi';

export default function LeadDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can } = useAuth();
  const forms = useForms();
  const toast = useToast();
  const navigate = useNavigate();
  const [converting, setConverting] = useState(false);
  const { data: l, isLoading, error } = useItem(`/leads/${id}/`);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Lead not found')} /> : <ErrorBox error={error} />;
  const phone = (l.phone || '').replace(/\D/g, '').replace(/^0/, '213');
  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/leads" label="Leads" />} title={l.name}
        subtitle={[l.company, t(labelOf(LEAD_SOURCES, l.source)), relative(l.created_at)].filter(Boolean).join(' · ')}
        actions={<RecordActions item={l} path="/leads/" fields={forms.lead} title="Edit lead" listUrl="/leads"
          canEdit={can('sales_write')} canDelete={can('ceo')}>
          {phone && <a href={`https://wa.me/${phone}`} target="_blank" rel="noreferrer"><Button variant="secondary" icon={MessageCircle}>WhatsApp</Button></a>}
          {l.deal_id ? <Link to={`/deals/${l.deal_id}`}><Button variant="secondary">{t('Open deal')}</Button></Link>
            : can('sales_write') && <Button icon={ArrowRightCircle} onClick={() => setConverting(true)}>{t('Convert to deal')}</Button>}
        </RecordActions>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="h-fit">
          <CardHeader title={t('Lead details')} action={<StatusBadge value={l.status} list={LEAD_STATUSES} />} />
          <div className="p-5">
            <DescList items={[
              [t('Phone'), l.phone ? <a href={`tel:${l.phone}`}><Ltr>{l.phone}</Ltr></a> : '—'], [t('Email'), l.email || '—'],
              [t('Social handle'), l.handle || '—'], [t('Source'), <Badge key="s" tone="violet">{t(labelOf(LEAD_SOURCES, l.source))}</Badge>],
              [t('Campaign'), l.campaign_name], [t('Interested in'), l.interest_name], [t('Branch'), t(labelOf(BRANCHES, l.branch))],
              [t('Owner'), l.owner_detail?.name], [t('Next follow-up'), dateTime(l.next_follow_up)],
              l.disqualify_reason && [t('Disqualify reason'), l.disqualify_reason],
            ]} />
            {l.notes && <p className="mt-4 whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-4 text-sm">{l.notes}</p>}
          </div>
        </Card>
        <div className="lg:col-span-2"><Timeline filter={{ lead: id }} defaults={{ lead: l.id }} /></div>
      </div>
      {converting && (
        <FormModal open onClose={() => setConverting(false)} title={t('Convert to deal')} path={`/leads/${l.id}/convert/`} submitLabel="Convert"
          invalidate={['/leads', '/deals', '/accounts', '/contacts']}
          fields={[
            { name: 'deal_title', label: 'Deal title', placeholder: `${l.interest_name || 'Project'} — ${l.company || l.name}`, span: 2 },
            { name: 'value', label: 'Value', type: 'money', hint: 'Defaults to the service price' },
            { name: 'expected_close', label: 'Expected close', type: 'date' },
            { name: 'account_id', label: 'Existing account (optional)', type: 'remote', path: '/accounts/', span: 2, hint: 'Leave empty to create a new account' },
          ]}
          onSaved={(deal) => { toast(t('Lead converted')); navigate(`/deals/${deal.id}`); }} />
      )}
    </div>
  );
}
