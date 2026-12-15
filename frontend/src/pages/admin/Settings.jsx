import { LogOut, Plus, Send, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, CardHeader, Field, IconButton, Input, PageHeader, Select, Textarea, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { LANGUAGES } from '../../lib/choices';
import { useList, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import ChangePasswordForm from '../../components/ChangePassword';
import CompanySettings from './CompanySettings';

function LookupList({ title, path, editable, deletable }) {
  const { t } = useI18n();
  const [value, setValue] = useState('');
  const { data } = useList(path);
  const add = useSave(() => api.post(path, { status: value }), [path]);
  const del = useSave((id) => api.del(`${path}${id}/`), [path]);
  return (
    <Card>
      <CardHeader title={t(title)} />
      <ul className="flex flex-wrap gap-2 p-4">
        {(data || []).map((r) => (
          <li key={r.id} className="inline-flex items-center gap-1 rounded-full bg-ink-100 dark:bg-ink-800 py-1 pe-1 ps-3 text-xs font-medium">
            {r.status}{deletable && <IconButton icon={Trash2} label={t('Delete')} className="h-6 w-6" onClick={() => del.mutate(r.id)} />}
          </li>
        ))}
      </ul>
      {editable && (
        <form className="flex gap-2 border-t border-ink-100 dark:border-ink-800 p-3" onSubmit={(e) => { e.preventDefault(); if (value.trim()) add.mutateAsync().then(() => setValue('')); }}>
          <Input value={value} maxLength={40} onChange={(e) => setValue(e.target.value)} placeholder={t('Add…')} />
          <Button type="submit" variant="secondary" icon={Plus} aria-label={t('Add')} />
        </form>
      )}
    </Card>
  );
}

export default function Settings() {
  const { t, lang, setLang } = useI18n();
  const { user, refresh, can, logout } = useAuth();
  const toast = useToast();
  const [signature, setSignature] = useState(null);
  const signatureValue = signature ?? user?.profile?.email_signature ?? '';
  const voice = useList('/voice/status/');
  const savePref = async (patch) => {
    await api.patch('/auth/me/', { profile: patch });
    await refresh();
    toast(t('Saved'));
  };
  const lookupsEditable = can('ceo') || ['COO', 'SALES'].includes(user?.role);
  return (
    <div className="space-y-6">
      <PageHeader title={t('Settings')} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('Preferences')} />
          <div className="space-y-4 p-5">
            <Field label={t('Language')}>
              <Select options={LANGUAGES} placeholder={false} value={lang} onChange={(e) => { setLang(e.target.value); savePref({ language: e.target.value }); }} />
            </Field>
            <label className="flex items-center justify-between text-sm"><span>{t('Dark mode')}</span>
              <input type="checkbox" className="h-4 w-4 accent-brand" checked={Boolean(user?.profile?.dark_mode)}
                onChange={(e) => { document.documentElement.classList.toggle('dark', e.target.checked); savePref({ dark_mode: e.target.checked }); }} /></label>
            <label className="flex items-center justify-between text-sm"><span>{t('Telegram notifications')}</span>
              <input type="checkbox" className="h-4 w-4 accent-brand" checked={Boolean(user?.profile?.notify_telegram)} onChange={(e) => savePref({ notify_telegram: e.target.checked })} /></label>
          </div>
        </Card>
        <Card>
          <CardHeader title={t('Telegram')} action={<Badge tone={user?.profile?.telegram_linked ? 'green' : 'gray'}>{user?.profile?.telegram_linked ? t('Linked') : t('Not linked')}</Badge>} />
          <div className="space-y-3 p-5 text-sm text-ink-600 dark:text-ink-300">
            <p>{t('Get your tasks at 10:00 and 16:00, plus instant alerts for new assignments and blockers.')}</p>
            {user?.telegram_link
              ? <a href={user.telegram_link} target="_blank" rel="noreferrer"><Button icon={Send}>{t(user?.profile?.telegram_linked ? 'Re-link Telegram' : 'Connect Telegram')}</Button></a>
              : <p className="text-xs text-ink-400">{can('ceo') ? t('The Telegram bot is not configured on the server yet (TELEGRAM_BOT_TOKEN / TELEGRAM_BOT_USERNAME).') : t('Telegram is not set up yet. Ask your administrator.')}</p>}
            <p className="text-xs text-ink-400">{t('After opening the bot, press Start. Your account links automatically within a minute.')}</p>
          </div>
        </Card>
        <Card>
          <CardHeader title={t('Email signature')} />
          <form className="space-y-4 p-5" onSubmit={(e) => { e.preventDefault(); savePref({ email_signature: signatureValue }).then(() => setSignature(null)); }}>
            <Field label={t('Signature')} hint={t('Added below every email you send from the Inbox.')}>
              <Textarea rows={4} value={signatureValue} placeholder={t('Name\nRole — Bizloop Consulting\n+213 …')}
                onChange={(e) => setSignature(e.target.value)} />
            </Field>
            <Button type="submit" disabled={signature === null}>{t('Save')}</Button>
          </form>
        </Card>
        <Card>
          <CardHeader title={t('Change password')} />
          <div className="space-y-5 p-5">
            <ChangePasswordForm />
            <div className="border-t border-ink-100 pt-4 dark:border-ink-800">
              <p className="mb-3 text-sm text-ink-600 dark:text-ink-300">{t('Lost a phone or signed in on a shared computer? End every session, including this one.')}</p>
              <Button variant="secondary" icon={LogOut} onClick={() => logout({ everywhere: true })}>{t('Sign out everywhere')}</Button>
            </div>
          </div>
        </Card>
        <Card>
          <CardHeader title={t('Voice input')} />
          <div className="space-y-2 p-5 text-sm">
            <p className="flex justify-between"><span>{t('Speech recognition')}</span><Badge tone={voice.data?.speech ? 'green' : 'gray'}>{voice.data?.speech ? t('Running') : t('Off')}</Badge></p>
            <p className="flex justify-between"><span>{t('Language model')}</span><Badge tone={voice.data?.language_model ? 'green' : 'amber'}>{voice.data?.language_model ? t('Running') : t('Quick rules only')}</Badge></p>
            <p className="pt-2 text-xs text-ink-400">{t('Both run locally on the Bizloop server. Typing a note works even when speech recognition is off.')}</p>
          </div>
        </Card>
      </div>
      {can('ceo') && <CompanySettings />}
      <h2 className="font-display text-lg font-bold">{t('Lists')}</h2>
      <div className="grid gap-6 lg:grid-cols-3">
        <LookupList title="Contact sources" path="/contact-sources/" editable={lookupsEditable} deletable={can('ceo')} />
        <LookupList title="Contact statuses" path="/contact-statuses/" editable={lookupsEditable} deletable={can('ceo')} />
        <LookupList title="Activity outcomes" path="/activity-statuses/" editable={lookupsEditable} deletable={can('ceo')} />
      </div>
    </div>
  );
}
