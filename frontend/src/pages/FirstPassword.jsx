import Logo from '../components/layout/Logo';
import ChangePasswordForm from '../components/ChangePassword';
import { Button } from '../components/ui';
import { useAuth } from '../lib/auth';
import { useI18n } from '../lib/i18n';

// Shown instead of the app while the password was chosen by someone else (audit 1.9, B2-04).
export default function FirstPassword() {
  const { t } = useI18n();
  const { user, logout } = useAuth();
  return (
    <div className="flex min-h-screen items-center justify-center bg-ink-50 p-4 dark:bg-ink-950">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-sm dark:bg-ink-900">
        <Logo />
        <h1 className="mt-6 font-display text-xl font-semibold text-ink-900 dark:text-white">{t('Choose your own password')}</h1>
        <p className="mb-5 mt-2 text-sm text-ink-600 dark:text-ink-300">
          {t('Your password was set by someone else. Enter it once more, then pick one only you know.')} ({user?.username})
        </p>
        <ChangePasswordForm />
        <Button variant="ghost" className="mt-3" onClick={() => logout()}>{t('Sign out')}</Button>
      </div>
    </div>
  );
}
