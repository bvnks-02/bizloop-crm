import { useState } from 'react';
import { Badge, Modal, PageHeader } from '../../components/ui';
import DataTable from '../../components/ui/DataTable';
import { dateTime } from '../../lib/format';
import { useI18n } from '../../lib/i18n';

const TONE = { create: 'green', update: 'blue', delete: 'red', void: 'amber', login: 'gray' };
const RESULT = { ok: { tone: 'green', label: 'Signed in' }, failed: { tone: 'red', label: 'Wrong password' }, locked: { tone: 'amber', label: 'Locked out' } };
const SKIP = new Set(['id', 'updated_at', 'created_at']);

// One readable line per row: sign-in outcome and address, or which fields a change touched.
function Summary({ row, t }) {
  const c = row.changes || {};
  if (row.action === 'login') {
    const r = RESULT[c.result];
    return <span className="flex flex-wrap items-center gap-2">{r && <Badge tone={r.tone}>{t(r.label)}</Badge>}<span className="text-xs text-ink-500" dir="ltr">{c.ip}</span></span>;
  }
  const keys = Object.keys(c).filter((k) => !SKIP.has(k));
  if (!keys.length) return <span className="text-ink-400">—</span>;
  return <span className="text-xs text-ink-500">{keys.slice(0, 3).join(', ')}{keys.length > 3 ? ` +${keys.length - 3}` : ''}</span>;
}
const ACTIONS = ['create', 'update', 'delete', 'void', 'login'].map((v) => ({ value: v, label: v }));

export default function AuditLog() {
  const { t } = useI18n();
  const [viewing, setViewing] = useState(null);
  return (
    <>
      <PageHeader title={t('Audit log')} subtitle={t('Who changed what, and when. Read-only.')} />
      <DataTable path="/audit-log/" onRowClick={setViewing} searchPlaceholder="Search record…"
        filters={[{ name: 'action', label: 'Action', options: ACTIONS }]}
        columns={[
          { key: 'created_at', label: 'When', render: (r) => dateTime(r.created_at) },
          { key: 'actor', label: 'Who', render: (r) => r.actor?.name || (r.action === 'login' ? r.object_repr : t('System')) },
          { key: 'action', label: 'Action', render: (r) => <Badge tone={TONE[r.action]}>{r.action}</Badge> },
          { key: 'model', label: 'Record', render: (r) => (r.action === 'login'
            ? <span className="font-medium">{t('Sign-in')}</span>
            : <span><span className="block font-medium">{r.object_repr}</span><span className="text-xs text-ink-500">{r.model} #{r.object_id}</span></span>) },
          { key: 'summary', label: 'Details', render: (r) => <Summary row={r} t={t} /> },
        ]} />
      {viewing && (
        <Modal open onClose={() => setViewing(null)} title={`${viewing.action} · ${viewing.object_repr}`} size="lg">
          <table className="w-full text-xs">
            <thead><tr className="text-ink-500"><th className="py-1 text-start">{t('Field')}</th><th className="py-1 text-start">{viewing.action === 'update' ? t('Before → After') : t('Value')}</th></tr></thead>
            <tbody className="divide-y divide-ink-100 dark:divide-ink-800">
              {Object.entries(viewing.changes || {}).map(([k, v]) => (
                <tr key={k}><td className="py-1.5 pe-3 font-mono">{k}</td>
                  <td className="py-1.5 font-mono break-all">{Array.isArray(v) && viewing.action === 'update' ? <><span className="text-red-600">{String(v[0])}</span> → <span className="text-emerald-600">{String(v[1])}</span></> : String(v)}</td></tr>
              ))}
            </tbody>
          </table>
        </Modal>
      )}
    </>
  );
}
