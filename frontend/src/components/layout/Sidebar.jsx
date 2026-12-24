import {
  Activity, BarChart3, Briefcase, Building2, CircleDollarSign, ClipboardList, FileText, FolderKanban, Handshake,
  LayoutDashboard, Mail, Megaphone, Package, Receipt, Repeat, ScrollText, Settings, ShieldCheck, Users, UserRound,
  Wallet, Coins, X, Inbox, Sparkles,
} from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../../lib/auth';
import { useI18n } from '../../lib/i18n';
import { cx } from '../ui';
import Logo from './Logo';

export function navSections(can) {
  return [
    { items: [{ to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
              { to: '/inbox', label: 'Inbox', icon: Mail },
              { to: '/write', label: 'Write emails', icon: Sparkles }] },
    {
      label: 'Sales', show: can('sales'), items: [
        { to: '/leads', label: 'Leads', icon: Inbox },
        { to: '/deals', label: 'Deals', icon: Handshake },
        { to: '/campaigns', label: 'Campaigns', icon: Megaphone },
        { to: '/quotes', label: 'Quotes', icon: FileText, show: can('billing') },
        { to: '/invoices', label: 'Invoices', icon: Receipt, show: can('billing') },
        { to: '/services', label: 'Services', icon: Package },
      ],
    },
    {
      label: 'CRM', items: [
        { to: '/accounts', label: 'Accounts', icon: Building2 },
        { to: '/contacts', label: 'Contacts', icon: UserRound },
        { to: '/activities', label: 'Activities', icon: Activity },
      ],
    },
    {
      label: 'Delivery', items: [
        { to: '/projects', label: 'Projects', icon: FolderKanban },
        { to: '/tasks', label: 'Tasks', icon: ClipboardList },
      ],
    },
    {
      label: 'Finance', show: can('finance'), items: [
        { to: '/finance', label: 'Overview', icon: CircleDollarSign, end: true },
        { to: '/finance/transactions', label: 'Transactions', icon: Wallet },
        { to: '/finance/accounts', label: 'Money accounts', icon: Briefcase },
        { to: '/finance/commissions', label: 'Commissions', icon: Coins },
        { to: '/finance/recurring', label: 'Recurring & budgets', icon: Repeat },
        { to: '/finance/reports', label: 'Reports', icon: BarChart3 },
      ],
    },
    {
      label: 'Admin', items: [
        { to: '/team', label: 'Team', icon: Users },
        { to: '/audit-log', label: 'Audit log', icon: ScrollText, show: can('audit') },
        { to: '/settings', label: 'Settings', icon: Settings },
      ],
    },
  ];
}

export default function Sidebar({ open, onClose }) {
  const { can, user } = useAuth();
  const { t } = useI18n();
  const sections = navSections(can).filter((s) => s.show !== false);
  return (
    <>
      <div className={cx('fixed inset-0 z-30 bg-midnight/50 lg:hidden', open ? 'block' : 'hidden')} onClick={onClose} aria-hidden />
      <aside className={cx('fixed inset-y-0 start-0 z-40 flex w-64 flex-col border-e border-ink-200/70 dark:border-ink-800 bg-white dark:bg-ink-950 transition-transform',
        open ? 'translate-x-0' : 'max-lg:ltr:-translate-x-full max-lg:rtl:translate-x-full')} aria-label="Main navigation">
        <div className="flex h-16 items-center justify-between px-5">
          <Logo />
          <button type="button" className="lg:hidden text-ink-500" onClick={onClose} aria-label="Close menu"><X size={20} /></button>
        </div>
        <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-6 pt-2">
          {sections.map((s, i) => (
            <div key={s.label || i}>
              {s.label && <p className="mb-1.5 px-3 text-[10px] font-bold uppercase tracking-[0.12em] text-ink-400">{t(s.label)}</p>}
              <ul className="space-y-0.5">
                {s.items.filter((it) => it.show !== false).map((it) => (
                  <li key={it.to}>
                    <NavLink to={it.to} end={it.end} onClick={onClose}
                      ref={(el) => { if (el?.getAttribute('aria-current') === 'page') el.scrollIntoView({ block: 'nearest' }); }}
                      className={({ isActive }) => cx('flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                        isActive ? 'bg-brand/10 text-brand dark:bg-brand/20 dark:text-violet-300' : 'text-ink-600 hover:bg-ink-100 hover:text-ink-900 dark:text-ink-300 dark:hover:bg-ink-800 dark:hover:text-white')}>
                      <it.icon size={18} aria-hidden />
                      {t(it.label)}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="border-t border-ink-100 dark:border-ink-800 px-5 py-3 text-xs text-ink-400">
          <span className="inline-flex items-center gap-1.5"><ShieldCheck size={14} /> {user?.role}</span>
        </div>
      </aside>
    </>
  );
}
