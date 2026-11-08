import { ChevronDown, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useDebounced, useList } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { cx, Spinner } from './index';

/* Searchable select backed by an API list endpoint. Value is the id; `initialLabel` shows the current choice. */
export default function RemoteSelect({ path, value, onChange, labelOf = (r) => r.name, initialLabel, params, placeholder, id, disabled }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [label, setLabel] = useState(initialLabel || '');
  const q = useDebounced(text, 250);
  const ref = useRef(null);
  const { data, isFetching } = useList(path, { search: q || undefined, page_size: 20, ...params }, { enabled: open });
  const rows = Array.isArray(data) ? data : data?.results || [];

  useEffect(() => { if (initialLabel) setLabel(initialLabel); }, [initialLabel]);
  useEffect(() => {
    const onDoc = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, []);

  return (
    <div ref={ref} className="relative">
      <div className={cx('flex h-10 w-full items-center rounded-lg border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 px-3 text-sm focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/20', disabled && 'opacity-60')}>
        <input id={id} disabled={disabled} className="w-full bg-transparent outline-none placeholder:text-ink-400 text-ink-900 dark:text-ink-50"
          value={open ? text : (value ? label : '')} placeholder={placeholder || t('Search')}
          onFocus={() => { setOpen(true); setText(''); }} onChange={(e) => setText(e.target.value)}
          role="combobox" aria-expanded={open} aria-autocomplete="list" />
        {value && !disabled ? (
          <button type="button" aria-label="Clear" className="text-ink-400 hover:text-ink-700" onClick={() => { onChange(''); setLabel(''); }}><X size={14} /></button>
        ) : <ChevronDown size={14} className="text-ink-400" />}
      </div>
      {open && (
        <ul role="listbox" className="absolute z-50 mt-1 max-h-60 w-full overflow-y-auto rounded-lg border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 py-1 shadow-lg">
          {isFetching && rows.length === 0 && <li className="flex justify-center py-3"><Spinner /></li>}
          {!isFetching && rows.length === 0 && <li className="px-3 py-2 text-sm text-ink-400">{t('No results')}</li>}
          {rows.map((r) => (
            <li key={r.id} role="option" aria-selected={String(r.id) === String(value)}>
              <button type="button" className="block w-full px-3 py-2 text-start text-sm hover:bg-ink-50 dark:hover:bg-ink-800"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => { onChange(r.id); setLabel(labelOf(r)); setOpen(false); }}>
                {labelOf(r)}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
