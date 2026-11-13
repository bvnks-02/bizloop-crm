import { Download, Search, Upload } from 'lucide-react';
import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, download } from '../../lib/api';
import { useDebounced, useList, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { Button, Card, cx, Empty, ErrorBox, Input, Loading, Pagination, Select, useToast } from './index';

/*
 columns: [{ key, label, render(row), className, hideOnMobile }], falsy entries are skipped
 filters: [{ name, label, options }]
*/
export default function DataTable({
  path, columns: allColumns, filters = [], baseParams = {}, rowLink, searchPlaceholder, exportName, importable,
  emptyTitle, emptyAction, toolbar, pageSize = 25, onRowClick,
}) {
  const columns = allColumns.filter(Boolean); // pages pass `can('x') && {...}` for role-gated columns
  const { t } = useI18n();
  const navigate = useNavigate();
  const toast = useToast();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [filterValues, setFilterValues] = useState({});
  const q = useDebounced(search, 300);
  const params = { ...baseParams, ...filterValues, search: q || undefined, page, page_size: pageSize };
  const { data, isLoading, isFetching, error } = useList(path, params);
  const rows = data?.results || [];
  const fileRef = useRef(null);
  const importer = useSave((file) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.post(`${path}import/`, fd);
  }, [path]);

  const onImport = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const r = await importer.mutateAsync(file);
      toast(`${t('Imported')}: ${r.created}`);
    } catch (err) {
      const first = err.data?.errors?.[0];
      toast(first ? `Line ${first.line}: ${JSON.stringify(first.errors)}` : err.message, 'red');
    }
  };

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-ink-100 dark:border-ink-800 p-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search size={16} className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-ink-400" />
          <Input value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder={t(searchPlaceholder || 'Search')} className="ps-9" aria-label={t('Search')} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {filters.map((f) => (
            <Select key={f.name} aria-label={t(f.label)} options={f.options} placeholder={`${t(f.label)}: ${t('All')}`}
              value={filterValues[f.name] || ''} className="w-auto min-w-[9rem]"
              onChange={(e) => { setFilterValues((s) => ({ ...s, [f.name]: e.target.value || undefined })); setPage(1); }} />
          ))}
          {toolbar}
          {exportName && (
            <Button variant="secondary" size="md" icon={Download}
              onClick={() => download(`${path}export/`, { ...baseParams, ...filterValues, search: q || undefined }, `${exportName}.csv`)}>
              <span className="hidden sm:inline">{t('Export')}</span>
            </Button>
          )}
          {importable && (
            <>
              <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" onChange={onImport} />
              <Button variant="secondary" icon={Upload} loading={importer.isPending} onClick={() => fileRef.current?.click()}>
                <span className="hidden sm:inline">{t('Import')}</span>
              </Button>
            </>
          )}
        </div>
      </div>
      {error && <div className="p-4"><ErrorBox error={error} /></div>}
      {isLoading ? <Loading /> : rows.length === 0 ? (
        <Empty title={q ? t('No results') : emptyTitle}>{!q && emptyAction}</Empty>
      ) : (
        <div className={cx('overflow-x-auto transition-opacity', isFetching && 'opacity-60')}>
          <table className="w-full text-sm">
            <thead className="bg-ink-50/70 dark:bg-ink-800/40 text-start text-[11px] font-semibold uppercase tracking-wide text-ink-500">
              <tr>
                {columns.map((c) => (
                  <th key={c.key} scope="col" className={cx('px-4 py-2.5 text-start font-semibold', c.hideOnMobile && 'hidden md:table-cell', c.className)}>{t(c.label)}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 dark:divide-ink-800">
              {rows.map((row) => {
                const link = rowLink?.(row);
                return (
                  <tr key={row.id}
                    onClick={() => (onRowClick ? onRowClick(row) : link && navigate(link))}
                    onKeyDown={(e) => { if (e.key === 'Enter' && link) navigate(link); }}
                    tabIndex={link || onRowClick ? 0 : undefined}
                    className={cx((link || onRowClick) && 'cursor-pointer hover:bg-ink-50 dark:hover:bg-ink-800/50 focus:bg-ink-50 focus:outline-none')}>
                    {columns.map((c) => (
                      <td key={c.key} className={cx('px-4 py-3 align-middle text-ink-700 dark:text-ink-200', c.hideOnMobile && 'hidden md:table-cell', c.className)}>
                        {c.render ? c.render(row) : (row[c.key] ?? '—')}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <Pagination page={page} count={data?.count} pageSize={pageSize} onChange={setPage} />
    </Card>
  );
}
