import { useState } from 'react';
import { api, setTokens } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useSave } from '../lib/hooks';
import { useI18n } from '../lib/i18n';
import { Button, ErrorBox, Field, Input, useToast } from './ui';

// The server ends every other session and returns a new token pair for this device (audit 1.9).
export default function ChangePasswordForm({ onDone }) {
  const { t } = useI18n();
  const toast = useToast();
  const { refresh } = useAuth();
  const [pw, setPw] = useState({ current_password: '', new_password: '' });
  const save = useSave(() => api.post('/auth/change-password/', pw));
  const submit = (e) => {
    e.preventDefault();
    save.mutateAsync().then(async (tokens) => {
      setTokens(tokens.access, tokens.refresh);
      setPw({ current_password: '', new_password: '' });
      toast(t('Password changed'));
      await refresh();
      onDone?.();
    }).catch(() => {});
  };
  return (
    <form className="space-y-4" onSubmit={submit}>
      <ErrorBox error={save.error} />
      <Field label={t('Current password')}><Input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
      <Field label={t('New password')} hint={t('At least 10 characters, not only numbers')}><Input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
      <Button type="submit" loading={save.isPending}>{t('Change password')}</Button>
    </form>
  );
}
