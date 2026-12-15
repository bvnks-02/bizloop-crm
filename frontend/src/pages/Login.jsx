import { Lock, User } from 'lucide-react';
import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import Logo from '../components/layout/Logo';
import { Button, ErrorBox, Field, Input, Select } from '../components/ui';
import { useAuth } from '../lib/auth';
import { LANGUAGES } from '../lib/choices';
import { IS_MAIL_HOST } from '../lib/host';
import { useI18n } from '../lib/i18n';

export default function Login() {
  const { t, lang, setLang } = useI18n();
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);

  if (user) return <Navigate to={location.state?.from || '/'} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate(location.state?.from || '/', { replace: true });
    } catch (err) {
      setError(err.status === 401 ? { message: t('Wrong username or password.') } : err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-midnight p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute -end-32 -top-32 h-96 w-96 rounded-full bg-brand/30 blur-3xl" />
        <div className="absolute -bottom-40 -start-20 h-96 w-96 rounded-full bg-amber/20 blur-3xl" />
        <Logo size={40} withText={false} />
        <div className="relative" dir="ltr">
          <h1 className="font-display text-4xl font-bold leading-tight">Listen. Reason. Act.<br />Report. Repeat.</h1>
          <p className="mt-4 max-w-md text-ink-300">{IS_MAIL_HOST
            ? t('Your @bizloop.consulting email, in the same place as your clients and deals.')
            : t('One place for every inquiry, deal, project, task and dinar at Bizloop.')}</p>
        </div>
        <p className="relative text-xs text-ink-400">© {new Date().getFullYear()} Bizloop AI</p>
      </div>
      <div className="flex flex-col justify-center px-6 py-12 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <div className="mb-10 flex items-center justify-between">
            <Logo />
            <Select aria-label={t('Language')} options={LANGUAGES} placeholder={false} value={lang} onChange={(e) => setLang(e.target.value)} className="w-auto" />
          </div>
          <h2 className="font-display text-2xl font-bold">{t('Welcome back')}</h2>
          <p className="mt-1 text-sm text-ink-500">{IS_MAIL_HOST ? t('Sign in to Bizloop Mail with your CRM account.') : t('Sign in to your Bizloop workspace.')}</p>
          <form onSubmit={submit} className="mt-8 space-y-4">
            <ErrorBox error={error} />
            <Field label={t('Username or email')}>
              <div className="relative">
                <User size={16} className="absolute start-3 top-1/2 -translate-y-1/2 text-ink-400" />
                <Input className="ps-9" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} autoFocus />
              </div>
            </Field>
            <Field label={t('Password')}>
              <div className="relative">
                <Lock size={16} className="absolute start-3 top-1/2 -translate-y-1/2 text-ink-400" />
                <Input className="ps-9" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
              </div>
            </Field>
            <Button type="submit" size="lg" className="w-full" loading={busy}>{t('Sign in')}</Button>
            <button type="button" onClick={() => setForgot(!forgot)} className="text-xs font-semibold text-brand">{t('Forgot password?')}</button>
            {forgot && <p className="rounded-lg bg-ink-100 dark:bg-ink-800 p-3 text-xs text-ink-600 dark:text-ink-300">{t('Accounts are managed by the CEO. Ask them to set a temporary password for you from Team.')}</p>}
          </form>
        </div>
      </div>
    </div>
  );
}
