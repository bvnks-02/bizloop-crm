import { useState } from 'react';
import { KeyRound } from 'lucide-react';
import { Badge, Button, Card, CardHeader, ConfirmDialog, Field, Input, Modal, Select, useToast } from './ui';
import { Ltr } from './ui/Bidi';
import { api } from '../lib/api';
import { date } from '../lib/format';
import { useList, useSave } from '../lib/hooks';
import { useI18n } from '../lib/i18n';

const PATH = '/auth/tokens/';
const EXPIRY = [{ value: '30', label: '30 days' }, { value: '90', label: '90 days' }, { value: '365', label: '1 year' },
  { value: 'never', label: 'Never' }];

function status(tok) {
  if (tok.revoked_at) return ['gray', 'Revoked'];
  if (tok.expires_at && new Date(tok.expires_at) <= new Date()) return ['amber', 'Expired'];
  return ['green', 'Active'];
}

// Personal access tokens for the MCP server and scripts (spec 003 §6). The clear token is shown once.
export default function AccessTokens() {
  const { t } = useI18n();
  const toast = useToast();
  const list = useList(PATH);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ name: '', scope: 'write', expiry: '90' });
  const [created, setCreated] = useState(null);
  const [revoking, setRevoking] = useState(null);
  const create = useSave((body) => api.post(PATH, body), [PATH]);
  const revoke = useSave((id) => api.post(`${PATH}${id}/revoke/`), [PATH]);
  const rows = Array.isArray(list.data) ? list.data : list.data?.results || [];

  const submit = () => create.mutateAsync({
    name: form.name.trim(), scope: form.scope, days: form.expiry === 'never' ? null : Number(form.expiry),
  }).then((tok) => { setCreating(false); setCreated(tok); setForm({ name: '', scope: 'write', expiry: '90' }); })
    .catch((e) => toast(e.message, 'red'));

  const copy = () => navigator.clipboard?.writeText(created.token).then(() => toast(t('Copied'), 'green'));

  return (
    <Card>
      <CardHeader title={t('Access tokens')} action={<Button size="sm" icon={KeyRound} onClick={() => setCreating(true)}>{t('New token')}</Button>} />
      <p className="px-5 pt-3 text-sm text-ink-500">{t('For the AI assistant (MCP) and scripts. A token acts as you.')}</p>
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {rows.map((tok) => {
          const [tone, label] = status(tok);
          return (
            <li key={tok.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm">
              <span className="min-w-0">
                <span className="font-medium">{tok.name}</span> <Ltr><span className="text-xs text-ink-400">{tok.prefix}…</span></Ltr>
                <span className="block text-xs text-ink-500">
                  {t(tok.scope === 'read' ? 'Read only' : 'Read and write')}
                  {' · '}{t('Expires')} {tok.expires_at ? date(tok.expires_at) : t('Never')}
                  {' · '}{t('Last used')} {tok.last_used_at ? date(tok.last_used_at) : '—'}
                </span>
              </span>
              <span className="flex items-center gap-2">
                <Badge tone={tone}>{t(label)}</Badge>
                {label === 'Active' && <Button size="sm" variant="secondary" onClick={() => setRevoking(tok)}>{t('Revoke')}</Button>}
              </span>
            </li>
          );
        })}
        {list.data && !rows.length && <li className="px-5 py-4 text-sm text-ink-400">{t('Nothing here yet')}</li>}
      </ul>

      <Modal open={creating} onClose={() => setCreating(false)} title={t('New token')}
        footer={<><Button variant="secondary" onClick={() => setCreating(false)}>{t('Cancel')}</Button>
          <Button loading={create.isPending} disabled={!form.name.trim()} onClick={submit}>{t('Create')}</Button></>}>
        <div className="space-y-4">
          <Field label={t('Name')} hint={t('Where you will use it, e.g. "Claude Code on my laptop"')} required>
            <Input value={form.name} maxLength={80} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label={t('Access')}>
            <Select value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })}
              options={[{ value: 'write', label: t('Read and write') }, { value: 'read', label: t('Read only') }]} />
          </Field>
          <Field label={t('Expires')}>
            <Select value={form.expiry} onChange={(e) => setForm({ ...form, expiry: e.target.value })}
              options={EXPIRY.map((o) => ({ ...o, label: t(o.label) }))} />
          </Field>
        </div>
      </Modal>

      <Modal open={Boolean(created)} onClose={() => setCreated(null)} title={t('Your new token')}
        footer={<><Button variant="secondary" onClick={() => setCreated(null)}>{t('Done')}</Button><Button onClick={copy}>{t('Copy')}</Button></>}>
        <p className="mb-3 text-sm text-amber-700 dark:text-amber-400">{t('Copy it now: it will not be shown again.')}</p>
        <Ltr><code className="block break-all rounded-lg bg-ink-50 p-3 text-xs dark:bg-ink-900">{created?.token}</code></Ltr>
      </Modal>

      <ConfirmDialog open={Boolean(revoking)} title={t('Revoke this token?')} confirmLabel={t('Revoke')}
        message={t('Anything using it stops working at once.')} loading={revoke.isPending}
        onClose={() => setRevoking(null)}
        onConfirm={() => revoke.mutateAsync(revoking.id).then(() => setRevoking(null)).catch((e) => toast(e.message, 'red'))} />
    </Card>
  );
}
