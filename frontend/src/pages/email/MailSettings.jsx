import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button, Card, CardHeader, Field, PageHeader, Select, Textarea, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { LANGUAGES } from '../../lib/choices';
import { useI18n } from '../../lib/i18n';

// Settings on mail.bizloop.consulting: only what concerns mail. The CRM's full settings stay in the CRM.
export default function MailSettings() {
  const { t, lang, setLang } = useI18n();
  const { user, refresh } = useAuth();
  const toast = useToast();
  const [signature, setSignature] = useState(null);
  const value = signature ?? user?.profile?.email_signature ?? '';
  const save = async (patch) => {
    await api.patch('/auth/me/', { profile: patch });
    await refresh();
    toast(t('Saved'));
  };
  return (
    <div className="mx-auto max-w-2xl space-y-6 py-4">
      <PageHeader title={t('Settings')} back={<Link to="/inbox" className="text-sm text-brand hover:underline">← {t('Inbox')}</Link>} />
      <Card>
        <CardHeader title={t('Email signature')} />
        <form className="space-y-4 p-5" onSubmit={(e) => { e.preventDefault(); save({ email_signature: value }).then(() => setSignature(null)); }}>
          <Field label={t('Signature')} hint={t('Added below every email you send from the Inbox.')}>
            <Textarea rows={5} value={value} placeholder={t('Name\nRole — Bizloop Consulting\n+213 …')} onChange={(e) => setSignature(e.target.value)} />
          </Field>
          <Button type="submit" disabled={signature === null}>{t('Save')}</Button>
        </form>
      </Card>
      <Card>
        <CardHeader title={t('Preferences')} />
        <div className="p-5">
          <Field label={t('Language')}>
            <Select options={LANGUAGES} placeholder={false} value={lang} onChange={(e) => { setLang(e.target.value); save({ language: e.target.value }); }} />
          </Field>
        </div>
      </Card>
    </div>
  );
}
