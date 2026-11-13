import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Avatar, Badge, Button, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { useAuth } from '../../lib/auth';
import { BRANCHES, LANGUAGES, labelOf, ROLES } from '../../lib/choices';
import { relative } from '../../lib/format';
import { useI18n } from '../../lib/i18n';

export default function Team() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [editing, setEditing] = useState(null);
  const ceo = can('ceo');
  const fields = [
    { name: 'first_name', label: 'First name', required: true },
    { name: 'last_name', label: 'Last name' },
    { name: 'username', label: 'Username', required: true, disabled: !ceo },
    { name: 'email', label: 'Email', type: 'email' },
    { name: 'role', label: 'Role', type: 'select', options: ROLES, default: 'CONTRIBUTOR', numeric: false, placeholder: false, disabled: !ceo },
    { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'GENERAL', numeric: false, placeholder: false },
    { name: 'job_title', label: 'Job title' },
    { name: 'phone', label: 'Phone', type: 'tel' },
    { name: 'employee_id', label: 'Employee ID' },
    { name: 'default_commission_rate', label: 'Default commission', type: 'percent', max: 100, disabled: !ceo },
    { name: 'language', label: 'Language', type: 'select', options: LANGUAGES, default: 'en', numeric: false, placeholder: false },
    { name: 'skills', label: 'Skills', placeholder: 'React, Django, motion design…' },
    ceo && { name: 'password', label: editing?.id ? 'New password (optional)' : 'Starting password', type: 'password', required: !editing?.id, hint: 'At least 10 characters' },
    ceo && { name: 'is_active', label: 'Active account', type: 'checkbox', default: true },
  ].filter(Boolean);
  const PROFILE = ['role', 'branch', 'job_title', 'phone', 'employee_id', 'default_commission_rate', 'language', 'skills'];
  const flatten = (u) => (u?.id ? { ...u, ...u.profile, password: '' } : {});
  const transform = (d) => {
    const profile = {};
    PROFILE.forEach((k) => { if (k in d) { profile[k] = d[k] ?? ''; delete d[k]; } });
    if (!ceo) { delete profile.role; delete profile.default_commission_rate; delete d.username; delete d.is_active; }
    if (profile.default_commission_rate === '') profile.default_commission_rate = 0;
    if (!d.password) delete d.password;
    return { ...d, profile };
  };
  return (
    <>
      <PageHeader title={t('Team')} subtitle={t('People, roles and branches')}
        actions={ceo && <Button icon={Plus} onClick={() => setEditing({})}>{t('Add member')}</Button>} />
      <DataTable path="/users/" searchPlaceholder="Search name, skill…" onRowClick={can('people_manage') ? setEditing : undefined}
        filters={[{ name: 'profile__role', label: 'Role', options: ROLES }, { name: 'profile__branch', label: 'Branch', options: BRANCHES }]}
        columns={[
          { key: 'name', label: 'Name', render: (u) => <span className="flex items-center gap-3"><Avatar name={u.name} size={30} />
            <span><span className="block font-semibold text-ink-900 dark:text-white">{u.name}</span><span className="text-xs text-ink-500">{u.profile.job_title || u.email}</span></span></span> },
          { key: 'role', label: 'Role', render: (u) => <Badge tone="violet">{t(labelOf(ROLES, u.profile.role))}</Badge> },
          { key: 'branch', label: 'Branch', hideOnMobile: true, render: (u) => t(labelOf(BRANCHES, u.profile.branch)) },
          { key: 'skills', label: 'Skills', hideOnMobile: true, render: (u) => <span className="line-clamp-1 text-xs">{u.profile.skills || '—'}</span> },
          { key: 'telegram', label: 'Telegram', hideOnMobile: true, render: (u) => <Badge tone={u.profile.telegram_linked ? 'green' : 'gray'}>{u.profile.telegram_linked ? t('Linked') : t('Not linked')}</Badge> },
          can('people_manage') && { key: 'last_login', label: 'Last seen', hideOnMobile: true, render: (u) => relative(u.last_login) },
          { key: 'is_active', label: 'Status', render: (u) => <Badge tone={u.is_active ? 'green' : 'gray'}>{t(u.is_active ? 'Active' : 'Inactive')}</Badge> },
        ]} />
      {editing && <FormModal open onClose={() => setEditing(null)} title={t(editing.id ? 'Edit member' : 'Add member')} size="lg"
        fields={fields} initial={flatten(editing)} path="/users/" invalidate={['/users']} transform={transform} />}
    </>
  );
}
