import { useState } from 'react';
import { money } from '../lib/format';

/* Lightweight SVG charts: no chart library, so the bundle stays small. */

export function BarChart({ data, series, height = 220 }) {
  // data: [{ label, [key]: number }]; series: [{ key, label, color }]
  const [active, setActive] = useState(null);
  if (!data?.length) return null;
  const max = Math.max(1, ...data.flatMap((d) => series.map((s) => Math.abs(Number(d[s.key]) || 0))));
  const groupW = 100 / data.length;
  const barW = (groupW * 0.7) / series.length;
  const shown = data[active ?? data.length - 1];
  return (
    <div>
      {/* Values of the hovered/tapped month (the last one by default): the bars alone carry no numbers (audit V1-16). */}
      <div className="mb-3 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-xs" aria-live="polite">
        <span className="font-semibold text-ink-700 dark:text-ink-200">{shown.label}</span>
        {series.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5 text-ink-500">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} />{s.label}
            <span className="font-semibold tabular-nums text-ink-800 dark:text-ink-100">{money(shown[s.key])}</span>
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 100 ${height / 3}`} preserveAspectRatio="none" className="w-full" style={{ height }} role="img"
        aria-label={series.map((s) => s.label).join(', ')} onMouseLeave={() => setActive(null)}>
        {data.map((d, i) => (
          <g key={d.label} onMouseEnter={() => setActive(i)} onClick={() => setActive(i)} className="cursor-pointer">
            <rect x={i * groupW} y="0" width={groupW} height={height / 3} fill={active === i ? 'rgba(124,58,237,0.06)' : 'transparent'} />
            {series.map((s, j) => {
              const v = Math.abs(Number(d[s.key]) || 0);
              const h = (v / max) * (height / 3 - 2);
              return (
                <rect key={s.key} x={i * groupW + groupW * 0.15 + j * barW} y={height / 3 - h} width={barW * 0.92} height={h}
                  rx="0.6" fill={s.color}>
                  <title>{`${d.label} · ${s.label}: ${money(d[s.key])}`}</title>
                </rect>
              );
            })}
          </g>
        ))}
      </svg>
      <div className="mt-2 flex text-[10px] text-ink-400">
        {data.map((d, i) => <span key={d.label} className={`flex-1 truncate text-center ${i === active ? 'font-semibold text-ink-700 dark:text-ink-200' : ''}`}>{d.label}</span>)}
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
