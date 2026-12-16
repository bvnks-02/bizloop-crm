import { AlertTriangle, ChevronLeft, ChevronRight, Inbox, Loader2, X } from 'lucide-react';
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { STATUS_TONE } from '../../lib/choices';
import { initials } from '../../lib/format';
import { useI18n } from '../../lib/i18n';

const cx = (...c) => c.filter(Boolean).join(' ');
export { cx };

const BTN = {
  primary: 'bg-brand text-white hover:bg-brand-dark shadow-sm shadow-brand/20',
  secondary: 'bg-white dark:bg-ink-800 text-ink-900 dark:text-ink-50 border border-ink-200 dark:border-ink-700 hover:bg-ink-50 dark:hover:bg-ink-700',
  ghost: 'text-ink-600 dark:text-ink-300 hover:bg-ink-100 dark:hover:bg-ink-800',
  danger: 'bg-red-600 text-white hover:bg-red-700',
  amber: 'bg-amber text-midnight hover:brightness-95',
};

export function Button({ variant = 'primary', size = 'md', loading, icon: Icon, children, className, ...props }) {
  const sizes = { sm: 'h-8 px-3 text-xs', md: 'h-10 px-4 text-sm', lg: 'h-11 px-5 text-sm' };
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || loading}
      className={cx('inline-flex items-center justify-center gap-2 rounded-lg font-semibold transition-colors',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/50 disabled:opacity-50 disabled:cursor-not-allowed',
        BTN[variant], sizes[size], className)}
    >
      {loading ? <Loader2 size={16} className="animate-spin" /> : Icon && <Icon size={16} aria-hidden />}
      {children}
    </button>
  );
}

// Unstyled button for rows, menu items and chips whose layout Button's fixed heights don't fit.
export function PlainButton({ className, ...props }) {
  return (
    <button type="button" {...props}
      className={cx('rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/50', className)} />
  );
}

export function IconButton({ icon: Icon, label, className, ...props }) {
  return (
    <button type="button" aria-label={label} title={label} {...props}
      className={cx('inline-flex h-11 w-11 sm:h-9 sm:w-9 items-center justify-center rounded-lg text-ink-500 hover:bg-ink-100 hover:text-ink-900 dark:hover:bg-ink-800 dark:hover:text-white transition-colors', className)}>
      <Icon size={18} aria-hidden />
    </button>
  );
}

const inputBase = 'rounded-lg border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 px-3 text-base sm:text-sm text-ink-900 dark:text-ink-50 placeholder:text-ink-400 focus:border-brand focus:ring-2 focus:ring-brand/20 focus:outline-none disabled:bg-ink-50 dark:disabled:bg-ink-800';

const width = (className) => (/(^|\s)w-/.test(className || '') ? '' : 'w-full');
export const Input = ({ className, ...p }) => <input {...p} className={cx(inputBase, width(className), 'h-11 sm:h-10', className)} />;
export const Textarea = ({ className, rows = 3, ...p }) => <textarea rows={rows} {...p} className={cx(inputBase, 'w-full py-2', className)} />;

export function Select({ options = [], placeholder, className, ...p }) {
  const { t } = useI18n();
  return (
    <select {...p} className={cx(inputBase, width(className), 'h-11 pe-8 sm:h-10', className)}>
      {placeholder !== false && <option value="">{placeholder || '—'}</option>}
      {options.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}
    </select>
  );
}

export function Field({ label, error, hint, required, children, className }) {
  return (
    <label className={cx('block', className)}>
      {label && <span className="mb-1.5 block text-xs font-semibold text-ink-600 dark:text-ink-300">{label}{required && <span className="text-red-500"> *</span>}</span>}
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-ink-400">{hint}</span>}
      {error && <span className="mt-1 block text-xs font-medium text-red-600">{Array.isArray(error) ? error.join(' ') : String(error)}</span>}
    </label>
  );
}

export function Card({ className, children, ...p }) {
  return <div {...p} className={cx('rounded-xl border border-ink-200/80 dark:border-ink-800 bg-white dark:bg-ink-900 shadow-sm', className)}>{children}</div>;
}

export function CardHeader({ title, action, className }) {
  return (
    <div className={cx('flex items-center justify-between gap-3 border-b border-ink-100 dark:border-ink-800 px-5 py-3.5', className)}>
      <h3 className="text-sm font-bold text-ink-900 dark:text-white">{title}</h3>
      {action}
    </div>
  );
}

const TONES = {
  gray: 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-200',
  violet: 'bg-brand/10 text-brand dark:bg-brand/20 dark:text-violet-300',
  blue: 'bg-sky-50 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300',
  green: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  amber: 'bg-amber-50 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
  red: 'bg-red-50 text-red-700 dark:bg-red-900/40 dark:text-red-300',
};

export function Badge({ tone = 'gray', children, className }) {
  return <span className={cx('inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold', TONES[tone], className)}>{children}</span>;
}

export function StatusBadge({ value, list }) {
  const { t } = useI18n();
  const label = list?.find((o) => o.value === value)?.label ?? value;
  return <Badge tone={STATUS_TONE[value] || 'gray'}>{t(label)}</Badge>;
}

export function Avatar({ name, size = 32, className }) {
  const hue = [...(name || '?')].reduce((a, c) => a + c.charCodeAt(0), 0) % 360;
  return (
    <span className={cx('inline-flex shrink-0 items-center justify-center rounded-full font-bold text-white', className)}
      style={{ width: size, height: size, fontSize: size * 0.38, background: `hsl(${hue} 55% 45%)` }} aria-hidden>
      {initials(name)}
    </span>
  );
}

export function Spinner({ className }) {
  return <Loader2 className={cx('animate-spin text-brand', className)} size={22} aria-label="Loading" />;
}

export function Loading() {
  return <div className="flex justify-center py-16"><Spinner /></div>;
}

export function Empty({ title, children, icon: Icon = Inbox }) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 rounded-full bg-ink-100 dark:bg-ink-800 p-3 text-ink-400"><Icon size={22} /></div>
      <p className="text-sm font-semibold text-ink-700 dark:text-ink-200">{typeof title === 'string' ? t(title) : title || t('Nothing here yet')}</p>
      {children && <div className="mt-2 text-sm text-ink-500">{children}</div>}
    </div>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
      <AlertTriangle size={16} className="mt-0.5 shrink-0" /> <span>{error.message || String(error)}</span>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions, back }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {back}
        <h1 className="truncate font-display text-2xl font-bold text-ink-900 dark:text-white">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Stat({ label, value, sub, tone, icon: Icon, onClick }) {
  const Tag = onClick ? 'button' : 'div';
  return (
    <Card className={cx('p-5 text-start', onClick && 'hover:border-brand/40 transition-colors')}>
      <Tag onClick={onClick} className="block w-full text-start">
        <div className="flex items-start justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">{label}</p>
          {Icon && <Icon size={18} className="text-brand" />}
        </div>
        <p className={cx('mt-2 font-display text-2xl font-bold tabular-nums', tone === 'red' ? 'text-red-600' : tone === 'green' ? 'text-emerald-600' : 'text-ink-900 dark:text-white')}>{value}</p>
        {sub && <p className="mt-1 text-xs text-ink-500">{sub}</p>}
      </Tag>
    </Card>
  );
}

export function Tabs({ tabs, value, onChange }) {
  const { t } = useI18n();
  return (
    <div role="tablist" className="flex gap-1 overflow-x-auto rounded-lg bg-ink-100 dark:bg-ink-800 p-1">
      {tabs.map((tab) => (
        <button key={tab.value} role="tab" aria-selected={value === tab.value} type="button" onClick={() => onChange(tab.value)}
          className={cx('whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-semibold transition-colors',
            value === tab.value ? 'bg-white dark:bg-ink-900 text-ink-900 dark:text-white shadow-sm' : 'text-ink-500 hover:text-ink-800 dark:hover:text-ink-200')}>
          {t(tab.label)}{tab.count !== undefined && <span className="ms-1.5 text-ink-400">{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Pagination({ page, count, pageSize = 25, onChange }) {
  const { t } = useI18n();
  const pages = Math.max(1, Math.ceil((count || 0) / pageSize));
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-between border-t border-ink-100 dark:border-ink-800 px-4 py-3 text-xs text-ink-500">
      <span>{count} · {page}/{pages}</span>
      <div className="flex gap-1">
        <Button size="sm" variant="secondary" icon={ChevronLeft} disabled={page <= 1} onClick={() => onChange(page - 1)}>{t('Previous')}</Button>
        <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>{t('Next')}<ChevronRight size={16} className="rtl:rotate-180" /></Button>
      </div>
    </div>
  );
}

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
const openModals = [];

// Accessible dialog: focus moves in, Tab stays inside, Escape closes only the top dialog, focus returns to the
// trigger. `onClose` is read through a ref so a parent re-render never steals focus from the field being typed in.
export function Modal({ open, onClose, title, children, footer, size = 'md' }) {
  const { t } = useI18n();
  const ref = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  const titleId = useRef(`m${Math.random().toString(36).slice(2, 8)}`).current;
  useEffect(() => {
    if (!open) return undefined;
    const opener = document.activeElement;
    openModals.push(titleId);
    const onKey = (e) => {
      if (openModals[openModals.length - 1] !== titleId) return;
      if (e.key === 'Escape') { e.stopPropagation(); closeRef.current?.(); return; }
      if (e.key !== 'Tab' || !ref.current) return;
      const items = [...ref.current.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (document.activeElement === last || !ref.current.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const timer = setTimeout(() => {
      if (!ref.current?.contains(document.activeElement)) ref.current?.querySelector('input,select,textarea')?.focus() || ref.current?.querySelector(FOCUSABLE)?.focus();
    }, 30);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('keydown', onKey);
      openModals.splice(openModals.indexOf(titleId), 1);
      document.body.style.overflow = openModals.length ? 'hidden' : prev;
      if (opener instanceof HTMLElement && document.contains(opener)) opener.focus();
    };
  }, [open, titleId]);
  if (!open) return null;
  const widths = { sm: 'max-w-md', md: 'max-w-xl', lg: 'max-w-3xl', xl: 'max-w-5xl' };
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <div className="absolute inset-0 bg-midnight/60 backdrop-blur-[2px]" onClick={onClose} />
      <div ref={ref} className={cx('relative flex max-h-[92vh] w-full flex-col rounded-t-2xl bg-white dark:bg-ink-900 shadow-2xl sm:rounded-2xl', widths[size])}>
        <div className="flex items-center justify-between border-b border-ink-100 dark:border-ink-800 px-5 py-4">
          <h2 id={titleId} className="font-display text-lg font-bold text-ink-900 dark:text-white">{title}</h2>
          <IconButton icon={X} label={t('Close')} onClick={onClose} />
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-ink-100 dark:border-ink-800 px-5 py-3">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

export function ProgressBar({ value, tone = 'brand' }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-ink-100 dark:bg-ink-800" role="progressbar" aria-valuenow={v} aria-valuemin={0} aria-valuemax={100}>
      <div className={cx('h-full rounded-full transition-all', tone === 'red' ? 'bg-red-500' : v >= 100 ? 'bg-emerald-500' : 'bg-brand')} style={{ width: `${v}%` }} />
    </div>
  );
}

export function DescList({ items }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
      {items.filter(Boolean).map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs font-semibold text-ink-500">{label}</dt>
          <dd className="mt-0.5 break-words text-sm text-ink-900 dark:text-ink-100">{value ?? '—'}</dd>
        </div>
      ))}
    </dl>
  );
}

// ---------------------------------------------------------------- toasts
const ToastContext = createContext(() => {});

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, tone = 'green') => {
    const id = Math.random().toString(36).slice(2);
    setItems((x) => [...x, { id, message, tone }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 4000);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4" aria-live="polite">
        {items.map((i) => (
          <div key={i.id} className={cx('pointer-events-auto rounded-lg px-4 py-2.5 text-sm font-medium text-white shadow-lg',
            i.tone === 'red' ? 'bg-red-600' : 'bg-midnight')}>{i.message}</div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

export function ConfirmDialog({ open, title, message, confirmLabel = 'Delete', variant = 'danger', onConfirm, onClose, loading, children }) {
  const { t } = useI18n();
  return (
    <Modal open={open} onClose={onClose} title={title} size="sm"
      footer={<><Button variant="secondary" onClick={onClose}>{t('Cancel')}</Button><Button variant={variant} loading={loading} onClick={onConfirm}>{t(confirmLabel)}</Button></>}>
      <p className="text-sm text-ink-600 dark:text-ink-300">{message}</p>
      {children}
    </Modal>
  );
}
