import { Bell, LogOut, Menu, Moon, Plus, Search, Settings, Sun, UserRound } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { relative } from '../../lib/format';
import { useDebounced, useList, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { useQuickAdd } from '../QuickAdd';
import VoiceInput from '../VoiceInput';
import { Avatar, Badge, cx, IconButton, Input, Spinner } from '../ui';

function useOutside(ref, onOut) {
  useEffect(() => {
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) onOut(); };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, [ref, onOut]);
}

const TYPE_LABEL = { account: 'Account', contact: 'Contact', lead: 'Lead', deal: 'Deal', invoice: 'Invoice', project: 'Project', task: 'Task' };

function GlobalSearch() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [open, setOpen] = useState(false);
  const dq = useDebounced(q, 250);
  const ref = useRef(null);
  useOutside(ref, () => setOpen(false));
  const { data, isFetching } = useList('/search/', { q: dq }, { enabled: dq.length >= 2 });
  const results = data?.results || [];

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); ref.current?.querySelector('input')?.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  return (
    <div ref={ref} className="relative w-full max-w-md">
      <Search size={16} className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-ink-400" />
      <Input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
        placeholder={`${t('Search')}…  ⌘K`} className="ps-9 bg-ink-50 dark:bg-ink-900 border-transparent" aria-label={t('Search')} />
      {open && dq.length >= 2 && (
        <div className="absolute z-40 mt-1 w-full overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 shadow-xl">
          {isFetching && !results.length ? <div className="flex justify-center p-4"><Spinner /></div> :
            results.length === 0 ? <p className="p-4 text-sm text-ink-400">{t('No results')}</p> : (
              <ul className="max-h-96 overflow-y-auto py-1">
                {results.map((r) => (
                  <li key={`${r.type}-${r.id}`}>
                    <button type="button" className="flex w-full items-center justify-between gap-3 px-4 py-2 text-start hover:bg-ink-50 dark:hover:bg-ink-800"
                      onClick={() => { setOpen(false); setQ(''); navigate(r.link); }}>
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-medium text-ink-900 dark:text-white">{r.label}</span>
                        {r.sub && <span className="block truncate text-xs text-ink-500">{r.sub}</span>}
                      </span>
                      <Badge>{t(TYPE_LABEL[r.type])}</Badge>
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </div>
      )}
    </div>
  );
}

function stripTags(s) { return (s || '').replace(/<[^>]+>/g, ''); }

function Notifications() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useOutside(ref, () => setOpen(false));
  const unread = useList('/notifications/unread/', undefined, { refetchInterval: 60000 });
  const list = useList('/notifications/', { page_size: 15 }, { enabled: open });
  const readAll = useSave(() => api.post('/notifications/read-all/'), ['/notifications']);
  const markRead = useSave((id) => api.patch(`/notifications/${id}/`, { read: true }), ['/notifications']);
  const count = unread.data?.count || 0;
  return (
    <div ref={ref} className="relative">
      <IconButton icon={Bell} label={t('Notifications')} onClick={() => setOpen(!open)} />
      {count > 0 && <span className="pointer-events-none absolute -top-0.5 end-0 min-w-[18px] rounded-full bg-amber px-1 text-center text-[10px] font-bold leading-[18px] text-midnight">{count > 99 ? '99+' : count}</span>}
      {open && (
        <div className="absolute end-0 z-40 mt-2 w-[min(92vw,380px)] overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 shadow-xl">
          <div className="flex items-center justify-between border-b border-ink-100 dark:border-ink-800 px-4 py-3">
            <span className="text-sm font-bold">{t('Notifications')}</span>
            <button type="button" className="text-xs font-semibold text-brand" onClick={() => readAll.mutate()}>{t('Mark all read')}</button>
          </div>
          <ul className="max-h-[420px] divide-y divide-ink-100 dark:divide-ink-800 overflow-y-auto">
            {list.isLoading && <li className="flex justify-center p-4"><Spinner /></li>}
            {(list.data?.results || []).map((n) => (
              <li key={n.id}>
                <button type="button" className={cx('block w-full px-4 py-3 text-start hover:bg-ink-50 dark:hover:bg-ink-800', !n.read && 'bg-brand/5')}
                  onClick={() => { markRead.mutate(n.id); setOpen(false); if (n.link) navigate(n.link); }}>
                  <span className="block text-sm font-semibold text-ink-900 dark:text-white">{n.title}</span>
                  {n.body && <span className="mt-0.5 line-clamp-3 whitespace-pre-line text-xs text-ink-500">{stripTags(n.body)}</span>}
                  <span className="mt-1 block text-[11px] text-ink-400">{relative(n.created_at)}</span>
                </button>
              </li>
            ))}
            {list.data && !list.data.results.length && <li className="p-4 text-sm text-ink-400">{t('Nothing here yet')}</li>}
          </ul>
        </div>
      )}
    </div>
  );
}

function UserMenu() {
  const { user, logout, refresh } = useAuth();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useOutside(ref, () => setOpen(false));
  const dark = Boolean(user?.profile?.dark_mode);
  const toggleDark = async () => {
    document.documentElement.classList.toggle('dark', !dark);
    await api.patch('/auth/me/', { profile: { dark_mode: !dark } }).catch(() => {});
    refresh();
  };
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen(!open)} className="flex items-center gap-2 rounded-lg p-1 hover:bg-ink-100 dark:hover:bg-ink-800" aria-label="User menu">
        <Avatar name={user?.name} size={32} />
        <span className="hidden text-start md:block">
          <span className="block text-sm font-semibold leading-tight text-ink-900 dark:text-white">{user?.name}</span>
          <span className="block text-[11px] leading-tight text-ink-500">{user?.profile?.job_title || user?.role}</span>
        </span>
      </button>
      {open && (
        <div className="absolute end-0 z-40 mt-2 w-52 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 py-1 shadow-xl">
          <Link to="/profile" onClick={() => setOpen(false)} className="flex items-center gap-2 px-4 py-2 text-sm hover:bg-ink-50 dark:hover:bg-ink-800"><UserRound size={16} /> {t('Profile')}</Link>
          <Link to="/settings" onClick={() => setOpen(false)} className="flex items-center gap-2 px-4 py-2 text-sm hover:bg-ink-50 dark:hover:bg-ink-800"><Settings size={16} /> {t('Settings')}</Link>
          <button type="button" onClick={toggleDark} className="flex w-full items-center gap-2 px-4 py-2 text-sm hover:bg-ink-50 dark:hover:bg-ink-800">{dark ? <Sun size={16} /> : <Moon size={16} />} {t('Dark mode')}</button>
          <button type="button" onClick={() => logout()} className="flex w-full items-center gap-2 px-4 py-2 text-sm text-red-600 hover:bg-ink-50 dark:hover:bg-ink-800"><LogOut size={16} /> {t('Sign out')}</button>
        </div>
      )}
    </div>
  );
}

function QuickAddMenu() {
  const { t } = useI18n();
  const { can, user } = useAuth();
  const open = useQuickAdd();
  const [menu, setMenu] = useState(false);
  const ref = useRef(null);
  useOutside(ref, () => setMenu(false));
  const items = [
    can('sales_write') && ['lead', 'New lead'],
    can('sales_write') && ['deal', 'New deal'],
    can('crm_write') && ['account', 'New account'],
    can('crm_write') && ['contact', 'New contact'],
    can('crm_write') && ['activity', 'New activity'],
    user?.role !== 'HR' && ['task', 'New task'],
    can('delivery_manage') && ['project', 'New project'],
    can('finance') && ['expense', 'New expense'],
  ].filter(Boolean);
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setMenu(!menu)} aria-label={t('New')}
        className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-brand px-3 text-sm font-semibold text-white hover:bg-brand-dark">
        <Plus size={16} /> <span className="hidden sm:inline">{t('New')}</span>
      </button>
      {menu && (
        <div className="absolute end-0 z-40 mt-2 w-48 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 py-1 shadow-xl">
          {items.map(([kind, label]) => (
            <button key={kind} type="button" className="block w-full px-4 py-2 text-start text-sm hover:bg-ink-50 dark:hover:bg-ink-800"
              onClick={() => { setMenu(false); open(kind); }}>{t(label)}</button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Topbar({ onMenu }) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-ink-200/70 dark:border-ink-800 bg-white/85 dark:bg-ink-950/85 px-4 backdrop-blur lg:px-8">
      <IconButton icon={Menu} label="Open menu" onClick={onMenu} className="lg:hidden" />
      <div className="hidden flex-1 sm:block"><GlobalSearch /></div>
      <div className="flex flex-1 justify-end gap-1.5 sm:flex-none">
        <QuickAddMenu />
        <VoiceInput />
        <Notifications />
        <UserMenu />
      </div>
    </header>
  );
}
