import { LogOut, Moon, Settings, Sparkles, Sun } from 'lucide-react';
import { Suspense, useEffect, useState } from 'react';
import { Link, Outlet, useNavigate } from 'react-router-dom';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { Avatar, IconButton, Loading, PlainButton } from '../ui';
import Logo from './Logo';

// The whole app on mail.bizloop.consulting: the mailbox and nothing else of the CRM.
export default function MailLayout() {
  const { t } = useI18n();
  const { user, logout, refresh } = useAuth();
  const navigate = useNavigate();
  const [menu, setMenu] = useState(false);
  const dark = Boolean(user?.profile?.dark_mode);

  useEffect(() => {
    const prev = document.title;
    document.title = 'Bizloop Mail';
    return () => { document.title = prev; };
  }, []);

  const toggleDark = async () => {
    document.documentElement.classList.toggle('dark', !dark);
    await api.patch('/auth/me/', { profile: { dark_mode: !dark } });
    refresh();
  };

  return (
    <div className="min-h-screen bg-ink-50 dark:bg-ink-950">
      <header className="flex h-14 items-center gap-3 border-b border-ink-100 bg-white px-4 dark:border-ink-800 dark:bg-ink-900">
        <Link to="/inbox" aria-label="Bizloop Mail"><Logo product="Mail" /></Link>
        <div className="ms-auto flex items-center gap-1">
          <Link to="/write" className="me-1 inline-flex h-10 items-center gap-2 rounded-lg px-3 text-sm font-semibold text-brand hover:bg-ink-100 dark:hover:bg-ink-800"><Sparkles size={16} /><span className="hidden sm:inline">{t('Write emails')}</span><span className="sr-only sm:hidden">{t('Write emails')}</span></Link>
          <IconButton icon={dark ? Sun : Moon} label={t('Dark mode')} onClick={toggleDark} />
          <IconButton icon={Settings} label={t('Settings')} onClick={() => navigate('/settings')} />
          <div className="relative">
            <PlainButton onClick={() => setMenu((m) => !m)} className="flex items-center gap-2 rounded-lg px-2 py-1 hover:bg-ink-100 dark:hover:bg-ink-800">
              <Avatar name={user?.name} size={30} />
              <span className="hidden text-sm font-medium sm:inline">{user?.name}</span>
            </PlainButton>
            {menu && (
              <div className="absolute end-0 z-30 mt-2 w-48 rounded-xl border border-ink-100 bg-white py-1 shadow-lg dark:border-ink-800 dark:bg-ink-900">
                <PlainButton onClick={() => logout()} className="flex w-full items-center gap-2 px-4 py-2 text-sm text-red-600 hover:bg-ink-50 dark:hover:bg-ink-800">
                  <LogOut size={16} /> {t('Sign out')}
                </PlainButton>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className="p-2 sm:p-4">
        <Suspense fallback={<Loading />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
