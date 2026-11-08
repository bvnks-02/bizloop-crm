import { ArrowLeft, Pencil, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import { useSave } from '../lib/hooks';
import { useI18n } from '../lib/i18n';
import { Button, ConfirmDialog, useToast } from './ui';
import { FormModal } from './ui/Form';

export function BackLink({ to, label }) {
  const { t } = useI18n();
  return (
    <Link to={to} className="mb-2 inline-flex items-center gap-1 text-xs font-semibold text-ink-500 hover:text-brand">
      <ArrowLeft size={14} className="rtl:rotate-180" /> {t(label)}
    </Link>
  );
}

/* Edit + delete buttons for a detail page. `path` is the collection URL, e.g. "/accounts/". */
export default function RecordActions({ item, path, fields, title, invalidate = [], listUrl, canEdit = true, canDelete = false, size, children }) {
  const { t } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const del = useSave(() => api.del(`${path}${item.id}/`), [path, ...invalidate]);
  return (
    <>
      {children}
      {canEdit && <Button variant="secondary" icon={Pencil} onClick={() => setEditing(true)}>{t('Edit')}</Button>}
      {canDelete && <Button variant="ghost" icon={Trash2} onClick={() => setDeleting(true)} aria-label={t('Delete')} />}
      {editing && (
        <FormModal open onClose={() => setEditing(false)} title={t(title)} fields={fields} initial={item} path={path}
          invalidate={[path, ...invalidate]} size={size} />
      )}
      <ConfirmDialog open={deleting} onClose={() => setDeleting(false)} title={t('Delete')} loading={del.isPending}
        message={t('This cannot be undone. The deletion is recorded in the audit log.')}
        onConfirm={async () => {
          try {
            await del.mutateAsync();
            toast(t('Deleted'));
            navigate(listUrl);
          } catch (e) {
            toast(e.message, 'red');
            setDeleting(false);
          }
        }} />
    </>
  );
}
