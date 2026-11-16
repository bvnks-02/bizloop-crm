import { Instagram, Mail, MessageCircle, Phone } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { useQuickAdd } from '../../components/QuickAdd';
import RecordActions, { BackLink } from '../../components/RecordActions';
import Timeline from '../../components/Timeline';
import { Avatar, Badge, Button, Card, CardHeader, DescList, Empty, ErrorBox, Loading, PageHeader } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { date, relative } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useItem } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { Ltr } from '../../components/ui/Bidi';

const waLink = (n) => `https://wa.me/${String(n).replace(/\D/g, '').replace(/^0/, '213')}`;

export default function ContactDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can } = useAuth();
  const forms = useForms();
  const quickAdd = useQuickAdd();
  const { data: c, isLoading, error } = useItem(`/contacts/${id}/`);
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Contact not found')} /> : <ErrorBox error={error} />;
  const defaults = { contact: c.id, contact_name: c.full_name, account: c.account, account_name: c.account_name };
  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/contacts" label="Contacts" />}
        title={<span className="flex items-center gap-3"><Avatar name={c.full_name || c.email} size={40} />{c.full_name || c.email}</span>}
        subtitle={[c.job_title, c.account_name].filter(Boolean).join(' · ')}
        actions={<RecordActions item={c} path="/contacts/" fields={forms.contact} title="Edit contact" listUrl="/contacts"
          canEdit={can('crm_write')} canDelete={can('ceo')}>
          {can('crm_write') && <Button onClick={() => quickAdd('activity', defaults)}>{t('Add activity')}</Button>}
        </RecordActions>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="h-fit">
          <CardHeader title={t('Contact information')} action={<Badge tone={c.isActive ? 'green' : 'gray'}>{t(c.isActive ? 'Active' : 'Inactive')}</Badge>} />
          <div className="space-y-3 p-5 text-sm">
            {c.email && <a href={`mailto:${c.email}`} className="flex items-center gap-2 text-brand"><Mail size={15} />{c.email}</a>}
            {c.phone && <a href={`tel:${c.phone}`} className="flex items-center gap-2"><Phone size={15} className="text-ink-400" /><Ltr>{c.phone}</Ltr></a>}
            {(c.whatsapp || c.phone) && <a href={waLink(c.whatsapp || c.phone)} target="_blank" rel="noreferrer" className="flex items-center gap-2 text-emerald-600"><MessageCircle size={15} />WhatsApp</a>}
            {c.instagram && <a href={`https://instagram.com/${c.instagram.replace('@', '')}`} target="_blank" rel="noreferrer" className="flex items-center gap-2 text-brand"><Instagram size={15} />{c.instagram}</a>}
            <DescList items={[
              [t('Account'), c.account ? <Link className="text-brand" to={`/accounts/${c.account}`}>{c.account_name}</Link> : '—'],
              [t('Owner'), c.owner_detail?.name], [t('Source'), c.source_name], [t('Status'), c.status_name],
              [t('Created'), date(c.createdAt)], [t('Last activity'), relative(c.last_activity)],
              [t('Activities'), c.activities_count],
            ]} />
            {c.address && <p className="whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-3"><span className="block text-xs font-semibold text-ink-500">{t('Address')}</span>{c.address}</p>}
            {c.description && <p className="whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-3"><span className="block text-xs font-semibold text-ink-500">{t('Notes')}</span>{c.description}</p>}
          </div>
        </Card>
        <div className="lg:col-span-2"><Timeline filter={{ contact: id }} defaults={defaults} /></div>
      </div>
    </div>
  );
}
