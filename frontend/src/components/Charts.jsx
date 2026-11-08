import { money } from '../lib/format';

/* Lightweight SVG charts: no chart library, so the bundle stays small. */

export function BarChart({ data, series, height = 220 }) {
  // data: [{ label, [key]: number }]; series: [{ key, label, color }]
  if (!data?.length) return null;
  const max = Math.max(1, ...data.flatMap((d) => series.map((s) => Math.abs(Number(d[s.key]) || 0))));
  const groupW = 100 / data.length;
  const barW = (groupW * 0.7) / series.length;
  return (
    <div>
      <svg viewBox={`0 0 100 ${height / 3}`} preserveAspectRatio="none" className="w-full" style={{ height }} role="img"
        aria-label={series.map((s) => s.label).join(', ')}>
        {data.map((d, i) => series.map((s, j) => {
          const v = Math.abs(Number(d[s.key]) || 0);
          const h = (v / max) * (height / 3 - 2);
          return (
            <rect key={`${i}-${s.key}`} x={i * groupW + groupW * 0.15 + j * barW} y={height / 3 - h} width={barW * 0.92} height={h}
              rx="0.6" fill={s.color}>
              <title>{`${d.label} · ${s.label}: ${money(d[s.key])}`}</title>
            </rect>
          );
        }))}
      </svg>
      <div className="mt-2 flex text-[10px] text-ink-400">
        {data.map((d) => <span key={d.label} className="flex-1 truncate text-center">{d.label}</span>)}
      </div>
      <div className="mt-3 flex flex-wrap gap-4 text-xs text-ink-500">
        {series.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} />{s.label}</span>
        ))}
      </div>
    </div>
  );
}

export function HBar({ rows, valueKey = 'total', labelKey = 'label', format = money, color = '#7C3AED' }) {
  const max = Math.max(1, ...rows.map((r) => Number(r[valueKey]) || 0));
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r[labelKey]}>
          <div className="mb-1 flex justify-between gap-3 text-xs">
            <span className="truncate font-medium text-ink-700 dark:text-ink-200">{r[labelKey]}</span>
            <span className="tabular-nums text-ink-500">{format(r[valueKey])}</span>
          </div>
          <div className="h-2 rounded-full bg-ink-100 dark:bg-ink-800">
            <div className="h-2 rounded-full" style={{ width: `${((Number(r[valueKey]) || 0) / max) * 100}%`, background: color }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
