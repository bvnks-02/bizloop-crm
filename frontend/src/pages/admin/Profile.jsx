import { useState } from 'react';
import { Avatar, Badge, Button, Card, CardHeader, DescList, Loading, PageHeader, Stat, StatusBadge } from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { useAuth } from '../../lib/auth';
import { BRANCHES, COMMISSION_STATUSES, labelOf, ROLES } from '../../lib/choices';
import { date, money, number } from '../../lib/format';
import { useItem, useList } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Profile() {
  const { t } = useI18n();
  const { user, refresh, can } = useAuth();
  const [editing, setEditing] = useState(false);
  const dash = useItem('/dashboard/');
  const done = useList('/tasks/', { assignee: user?.id, status: 'DONE', page_size: 1 });
  const commissions = useList('/finance/commissions/', { contributor: user?.id, page_size: 50 }, { enabled: can('finance') });
  if (!user) return <Loading />;
  const p = user.profile;
  return (
    <div className="space-y-6">
      <PageHeader title={<span className="flex items-center gap-3"><Avatar name={user.name} size={44} />{user.name}</span>}
        subtitle={[p.job_title, t(labelOf(ROLES, user.role)), t(labelOf(BRANCHES, p.branch))].filter(Boolean).join(' · ')}
        actions={<Button variant="secondary" onClick={() => setEditing(true)}>{t('Edit profile')}</Button>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label={t('Open tasks')} value={number(dash.data?.my_tasks.open)} />
        <Stat label={t('Overdue')} value={number(dash.data?.my_tasks.overdue)} tone={dash.data?.my_tasks.overdue ? 'red' : undefined} />
        <Stat label={t('Tasks completed')} value={number(done.data?.count)} tone="green" />
        <Stat label={t('Blocked')} value={number(dash.data?.my_tasks.blocked)} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('Professional details')} />
          <div className="p-5"><DescList items={[
            [t('Email'), user.email || '—'], [t('Phone'), p.phone || '—'], [t('Employee ID'), p.employee_id || '—'],
            [t('Joined'), date(user.date_joined)], [t('Role'), <Badge key="r" tone="violet">{t(labelOf(ROLES, user.role))}</Badge>],
            [t('Skills'), p.skills || '—'],
          ]} /></div>
        </Card>
        {can('finance') && (
          <Card>
            <CardHeader title={t('My commissions')} />
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {(commissions.data?.results || []).map((c) => (
                <li key={c.id} className="flex items-center justify-between px-5 py-3 text-sm"><span>{c.project_name}</span>
                  <span className="flex items-center gap-2 tabular-nums">{money(c.estimated_amount)}<StatusBadge value={c.status} list={COMMISSION_STATUSES} /></span></li>
              ))}
              {commissions.data && !commissions.data.results.length && <li className="px-5 py-4 text-sm text-ink-400">{t('Nothing here yet')}</li>}
            </ul>
          </Card>
        )}
      </div>
      {editing && (
        <FormModal open onClose={() => setEditing(false)} title={t("Edit profile")} path="/auth/"
          initial={{ id: 'me', first_name: user.first_name, last_name: user.last_name, email: user.email, job_title: p.job_title, phone: p.phone, skills: p.skills }}
          fields={[{ name: 'first_name', label: 'First name' }, { name: 'last_name', label: 'Last name' }, { name: 'email', label: 'Email', type: 'email' },
            { name: 'phone', label: 'Phone', type: 'tel' }, { name: 'job_title', label: 'Job title' }, { name: 'skills', label: 'Skills', span: 2 }]}
          transform={({ job_title, phone, skills, ...rest }) => ({ ...rest, profile: { job_title, phone, skills } })}
          onSaved={() => refresh()} invalidate={['/users']} />
      )}
    </div>
  );
}
