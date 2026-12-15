import { FileText, Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, ConfirmDialog, IconButton, Modal, PageHeader, Select, useToast } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { FormModal } from '../../components/ui/Form';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useList, useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { relative } from '../../lib/format';

const TEMPLATE_FIELDS = [
  { name: 'name', label: 'Template name', required: true, span: 2 },
  { name: 'subject', label: 'Subject', span: 2 },
  { name: 'body', label: 'Message', type: 'textarea', rows: 6, span: 2, required: true },
];

function TemplatesManager({ open, onClose, templates }) {
  const { t } = useI18n();
  const toast = useToast();
  const { user, can } = useAuth();
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const del = useSave((id) => api.del(`/email/templates/${id}/`), ['/email/templates']);
  const canWrite = user?.role && user.role !== 'CONTRIBUTOR';

  return (
    <>
      <Modal open={open && !editing} onClose={onClose} title={t('Email templates')} size="lg"
        footer={canWrite && <Button icon={Plus} onClick={() => setEditing({})}>{t('New template')}</Button>}>
        {templates.length === 0
          ? <p className="text-sm text-ink-500">{t('No templates yet')}</p>
          : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {templates.map((tpl) => (
                <li key={tpl.id} className="flex items-start gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-ink-900 dark:text-white">{tpl.name}</p>
                    <p className="truncate text-sm text-ink-500">{tpl.subject || tpl.body}</p>
                  </div>
                  {canWrite && <IconButton icon={Pencil} label={t('Edit')} onClick={() => setEditing(tpl)} />}
                  {can('ceo') && <IconButton icon={Trash2} label={t('Delete')} onClick={() => setDeleting(tpl)} />}
                </li>
              ))}
            </ul>
          )}
      </Modal>
      <FormModal open={Boolean(editing)} onClose={() => setEditing(null)}
        title={editing?.id ? t('Edit template') : t('New template')}
        path="/email/templates/" invalidate={['/email/templates']} initial={editing?.id ? editing : undefined}
        fields={TEMPLATE_FIELDS} />
      <ConfirmDialog open={Boolean(deleting)} title={t('Delete template')} message={deleting?.name}
        loading={del.isPending} onClose={() => setDeleting(null)}
        onConfirm={async () => { await del.mutateAsync(deleting.id); toast(t('Deleted')); setDeleting(null); }} />
    </>
  );
}

export default function Inbox() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [compose, setCompose] = useState(null);
  const [templatesOpen, setTemplatesOpen] = useState(false);
  const addresses = useOptions('/email/addresses/', (a) => ({ value: a.id, label: a.label || a.address }));
  const templates = useList('/email/templates/').data || [];
  const templateOptions = templates.map((tpl) => ({ value: String(tpl.id), label: tpl.name }));
  const hasSignature = Boolean(user?.profile?.email_signature?.trim());

  const startFromTemplate = (id) => {
    const tpl = templates.find((x) => String(x.id) === id);
    if (tpl) setCompose({ subject: tpl.subject, body: tpl.body });
  };

  return (
    <>
      <PageHeader title={t('Inbox')} subtitle={t('Email sent and received through bizloop.consulting, via Resend — no separate mailbox.')}
        actions={(
          <>
            {templateOptions.length > 0 && (
              <Select className="w-48" options={templateOptions} placeholder={t('From template…')} value=""
                onChange={(e) => startFromTemplate(e.target.value)} />
            )}
            <Button variant="secondary" icon={FileText} onClick={() => setTemplatesOpen(true)}>{t('Templates')}</Button>
            <Button icon={Plus} onClick={() => setCompose({})}>{t('Compose')}</Button>
          </>
        )} />
      <DataTable path="/email/threads/" searchPlaceholder="Search subject…"
        rowLink={(r) => `/inbox/${r.id}`}
        emptyTitle={t('No threads yet')}
        columns={[
          { key: 'address_label', label: 'From address', render: (r) => <Badge tone="violet">{r.address_label}</Badge> },
          { key: 'subject', label: 'Subject', render: (r) => (
            <span className="block font-semibold text-ink-900 dark:text-white">{r.subject || t('(no subject)')}</span>) },
          { key: 'contact_name', label: 'Contact', hideOnMobile: true, render: (r) => r.contact_name || r.account_name || '—' },
          { key: 'preview', label: 'Preview', hideOnMobile: true, render: (r) => (
            <span className="block max-w-xs truncate text-ink-500">{r.last_message?.body}</span>) },
          { key: 'last_message_at', label: 'Last activity', render: (r) => relative(r.last_message_at) },
        ]} />
      <FormModal open={Boolean(compose)} onClose={() => setCompose(null)} title={t('Compose')} submitLabel="Send"
        path="/email/threads/compose/" invalidate={['/email/threads']} initial={compose || undefined}
        fields={[
          { name: 'address', label: 'From address', type: 'select', options: addresses, required: true, span: 2 },
          { name: 'to', label: 'To', type: 'email', required: true },
          { name: 'subject', label: 'Subject', required: true },
          { name: 'body', label: 'Message', type: 'textarea', rows: 8, span: 2, required: true,
            hint: hasSignature ? 'Your signature is added automatically.' : 'Add an email signature in Settings.' },
        ]} />
      <TemplatesManager open={templatesOpen} onClose={() => setTemplatesOpen(false)} templates={templates} />
    </>
  );
}
