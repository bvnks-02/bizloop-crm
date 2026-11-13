import { Globe, Mail, MapPin, Phone } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { useQuickAdd } from '../../components/QuickAdd';
import RecordActions, { BackLink } from '../../components/RecordActions';
import Timeline from '../../components/Timeline';
import { Avatar, Badge, Button, Card, CardHeader, DescList, Empty, ErrorBox, Loading, PageHeader, StatusBadge } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { DEAL_STAGES, INDUSTRIES, labelOf, PROJECT_STATUSES } from '../../lib/choices';
import { date, money, relative } from '../../lib/format';
import { useForms } from '../../lib/forms';
import { useItem, useList } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { Ltr } from '../../components/ui/Bidi';

export default function AccountDetail() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can } = useAuth();
  const forms = useForms();
  const quickAdd = useQuickAdd();
  const { data: a, isLoading, error } = useItem(`/accounts/${id}/`);
  const contacts = useList('/contacts/', { account: id, page_size: 50 });
  const deals = useList('/deals/', { account: id, page_size: 50 }, { enabled: can('sales') });
  const projects = useList('/projects/', { account: id, page_size: 50 });
  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Account not found')} /> : <ErrorBox error={error} />;

  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/accounts" label="Accounts" />}
        title={<span className="flex items-center gap-3"><Avatar name={a.name} size={40} />{a.name}</span>}
        subtitle={[a.industry && t(labelOf(INDUSTRIES, a.industry)), a.city].filter(Boolean).join(' · ')}
        actions={<RecordActions item={a} path="/accounts/" fields={forms.account} title="Edit account" listUrl="/accounts"
          canEdit={can('crm_write')} canDelete={can('ceo')}>
          {can('sales_write') && <Button variant="secondary" onClick={() => quickAdd('deal', { account: a.id, account_name: a.name })}>{t('New deal')}</Button>}
        </RecordActions>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <CardHeader title={t('Account information')} action={<Badge tone={a.isActive ? 'green' : 'gray'}>{t(a.isActive ? 'Active' : 'Inactive')}</Badge>} />
            <div className="space-y-3 p-5 text-sm">
              {a.email && <a href={`mailto:${a.email}`} className="flex items-center gap-2 text-brand"><Mail size={15} />{a.email}</a>}
              {a.phone && <a href={`tel:${a.phone}`} className="flex items-center gap-2"><Phone size={15} className="text-ink-400" /><Ltr>{a.phone}</Ltr></a>}
              {a.website && <a href={a.website} target="_blank" rel="noreferrer" className="flex items-center gap-2 text-brand"><Globe size={15} />{a.website}</a>}
              {(a.address || a.city) && <p className="flex items-center gap-2"><MapPin size={15} className="text-ink-400" />{[a.address, a.city].filter(Boolean).join(', ')}</p>}
              <DescList items={[
                [t('Owner'), a.owner_detail?.name], [t('Created'), date(a.createdAt)],
                [t('Last activity'), relative(a.last_activity)], can('sales') && [t('Open deals'), money(a.open_deals_value || 0)],
              ]} />
              {can('sales') && (a.legal_name || a.nif || a.nis || a.rc || a.ai || a.billing_address) && (
                <div className="border-t border-ink-100 dark:border-ink-800 pt-3">
                  <DescList items={[
                    a.legal_name && [t('Legal name'), a.legal_name],
                    a.nif && ['NIF', <span key="nif" dir="ltr">{a.nif}</span>], a.nis && ['NIS', <span key="nis" dir="ltr">{a.nis}</span>],
                    a.rc && ['RC', <span key="rc" dir="ltr">{a.rc}</span>], a.ai && ["Article d'imposition", <span key="ai" dir="ltr">{a.ai}</span>],
                    a.billing_address && [t('Billing address'), <span key="ba" className="whitespace-pre-line">{a.billing_address}</span>],
                  ]} />
                </div>
              )}
              {a.description && <p className="whitespace-pre-line border-t border-ink-100 dark:border-ink-800 pt-3 text-ink-600 dark:text-ink-300">{a.description}</p>}
            </div>
          </Card>
          {a.billing && (
            <Card>
              <CardHeader title={t('Money')} action={<Link to={`/invoices?account=${a.id}`} className="text-xs font-medium text-brand">{t('Invoices')}</Link>} />
              <div className="p-5"><DescList items={[
                [t('Invoiced'), money(a.billing.invoiced)], [t('Paid'), money(a.billing.paid)],
                [t('Outstanding'), money(a.billing.outstanding)],
                [t('Overdue'), Number(a.billing.overdue) > 0 ? <span key="od" className="font-semibold text-red-600 dark:text-red-400">{money(a.billing.overdue)}</span> : money(0)],
              ]} /></div>
            </Card>
          )}
          <Card>
            <CardHeader title={`${t('Contacts')} (${contacts.data?.count ?? 0})`}
              action={can('crm_write') && <Button size="sm" variant="secondary" onClick={() => quickAdd('contact', { account: a.id, account_name: a.name })}>{t('Add')}</Button>} />
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {(contacts.data?.results || []).map((c) => (
                <li key={c.id}><Link to={`/contacts/${c.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/50">
                  <Avatar name={c.full_name} size={28} />
                  <span className="min-w-0"><span className="block truncate text-sm font-medium">{c.full_name || c.email}</span>
                    <span className="block truncate text-xs text-ink-500">{c.job_title || c.email}</span></span></Link></li>
              ))}
            </ul>
          </Card>
        </div>
        <div className="space-y-6 lg:col-span-2">
          {can('sales') && (
            <Card>
              <CardHeader title={t('Deals')} />
              {(deals.data?.results || []).length === 0 ? <Empty /> : (
                <ul className="divide-y divide-ink-100 dark:divide-ink-800">
                  {deals.data.results.map((d) => (
                    <li key={d.id}><Link to={`/deals/${d.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/50">
                      <span className="truncate text-sm font-medium">{d.title}</span>
                      <span className="flex items-center gap-2 text-sm tabular-nums">{money(d.value)} <StatusBadge value={d.stage} list={DEAL_STAGES} /></span></Link></li>
                  ))}
                </ul>
              )}
            </Card>
          )}
          {(projects.data?.results || []).length > 0 && (
            <Card>
              <CardHeader title={t('Projects')} />
              <ul className="divide-y divide-ink-100 dark:divide-ink-800">
                {projects.data.results.map((p) => (
                  <li key={p.id}><Link to={`/projects/${p.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/50">
                    <span className="truncate text-sm font-medium">{p.name}</span><StatusBadge value={p.status} list={PROJECT_STATUSES} /></Link></li>
                ))}
              </ul>
            </Card>
          )}
          <Timeline filter={{ account: id }} defaults={{ account: a.id, account_name: a.name }} />
        </div>
      </div>
    </div>
  );
}
