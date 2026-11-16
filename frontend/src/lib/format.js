const LOCALE = { en: 'en-GB', fr: 'fr-DZ', ar: 'ar-DZ' };
let current = 'en';
export function setFormatLocale(lang) { current = lang; }
const loc = () => LOCALE[current] || 'en-GB';

// Money is exchanged as decimal strings and never goes through a float (constitution II, audit F5-04).
// One house format in every language, identical to core/formatting.py on the server (audit V1-01, V1-24):
// `178 000,00 DA` (no-break spaces), compact `1,4 M DA` for cards. Both sides are checked against
// backend/tests/fixtures/money_format.json (`npm run check:format`).
export const NBSP = '\u00a0';

// Decimal string or number -> BigInt in units of 10^-scale, rounded half away from zero (Python ROUND_HALF_UP).
function toUnits(value, scale) {
  let str = typeof value === 'number' ? String(value) : String(value ?? '').trim();
  if (/e/i.test(str)) str = Number(str).toFixed(20);
  const m = /^([+-])?(\d*)(?:\.(\d*))?$/.exec(str);
  if (!m || (m[2] === '' && !m[3])) return null;
  const frac = (m[3] || '').padEnd(scale + 1, '0');
  let units = BigInt((m[2] || '0') + frac.slice(0, scale));
  if (frac[scale] >= '5') units += 1n;
  return m[1] === '-' ? -units : units;
}
export const toCents = (value) => toUnits(value, 2);
const halfDiv = (a, b) => (a >= 0n ? (2n * a + b) / (2n * b) : -((-2n * a + b) / (2n * b)));

// BigInt cents -> '1234.50' (what the API accepts).
export function centsToString(cents) {
  const neg = cents < 0n;
  const abs = neg ? -cents : cents;
  return `${neg ? '-' : ''}${abs / 100n}.${String(abs % 100n).padStart(2, '0')}`;
}

function group(digits) {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
}

export function formatMoney(value, { compact = false, currency = 'DA' } = {}) {
  const cents = toCents(value);
  if (cents === null) return value === null || value === undefined || value === '' ? '—' : String(value);
  const sign = cents < 0n ? '-' : '';
  const v = cents < 0n ? -cents : cents;
  let text;
  if (!compact) {
    text = `${group(String(v / 100n))},${String(v % 100n).padStart(2, '0')}`;
  } else if (v < 100000n) {
    text = group(String(halfDiv(v, 100n)));
  } else {
    // 999 600 rounds to 1 000 K, so pick the unit after rounding.
    const [unit, size] = halfDiv(v, 100000n) < 1000n ? ['K', 100000n] : ['M', 100000000n];
    const tenths = halfDiv(v * 10n, size);
    text = tenths >= 100n
      ? `${group(String(halfDiv(v, size)))}${NBSP}${unit}`
      : `${tenths / 10n}${tenths % 10n ? `,${tenths % 10n}` : ''}${NBSP}${unit}`;
  }
  return `${sign}${text}${currency ? NBSP + currency : ''}`;
}

// Arabic text reorders numbers placed inside it ("107 100,00 DA" read backwards). In Arabic, wrap amounts and
// numbers in a left-to-right isolate (U+2066 … U+2069) so they keep their order wherever they are embedded.
export const isolate = (text) => (current === 'ar' && text ? `\u2066${text}\u2069` : text);
export const money = (value, opts) => isolate(formatMoney(value, opts));

// Quote/invoice preview with the server's rule: each line rounded to the cent, then discount, then tax
// (sales.models.document_totals). Returns decimal strings.
export function lineAmount(quantity, unitPrice) {
  const q = toUnits(quantity || 0, 2);
  const p = toCents(unitPrice || 0);
  return q === null || p === null ? 0n : halfDiv(q * p, 100n);
}

export function documentTotals(lines, discount, taxRate) {
  const subtotal = lines.reduce((s, l) => s + lineAmount(l.quantity, l.unit_price), 0n);
  let taxable = subtotal - (toCents(discount || 0) ?? 0n);
  if (taxable < 0n) taxable = 0n;
  const tax = halfDiv(taxable * (toUnits(taxRate || 0, 2) ?? 0n), 10000n);
  return { subtotal: centsToString(subtotal), tax: centsToString(tax), total: centsToString(taxable + tax) };
}

export function sumMoney(values) {
  return centsToString(values.reduce((s, v) => s + (toCents(v || 0) ?? 0n), 0n));
}

export function number(value) {
  if (value === null || value === undefined) return '—';
  const n = Number(value);
  if (Number.isNaN(n)) return String(value);
  const [whole, frac] = String(Math.abs(n)).split('.');
  return isolate(`${n < 0 ? '-' : ''}${group(whole)}${frac ? `,${frac}` : ''}`);
}

export function date(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString(loc(), { day: '2-digit', month: 'short', year: 'numeric' });
}

// '2026-05' -> 'May 26' / 'mai 26' (chart axes and report tables, audit V1-16).
export function monthLabel(ym) {
  if (!ym) return '—';
  const d = new Date(`${String(ym).slice(0, 7)}-01T00:00:00`);
  if (Number.isNaN(d.getTime())) return String(ym);
  return d.toLocaleDateString(loc(), { month: 'short', year: '2-digit' });
}

export function dateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  return d.toLocaleString(loc(), { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}

export function relative(value) {
  if (!value) return '—';
  const diff = (new Date(value).getTime() - Date.now()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(loc(), { numeric: 'auto' });
  const abs = Math.abs(diff);
  if (abs < 60) return rtf.format(Math.round(diff), 'second');
  if (abs < 3600) return rtf.format(Math.round(diff / 60), 'minute');
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), 'hour');
  if (abs < 86400 * 30) return rtf.format(Math.round(diff / 86400), 'day');
  return date(value);
}

export function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('') || '?';
}

export function toInputDate(value) {
  if (!value) return '';
  return String(value).slice(0, 10);
}

export function toInputDateTime(value) {
  if (!value) return '';
  const d = new Date(value);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fromInputDateTime(value) {
  return value ? new Date(value).toISOString() : null;
}

export function today() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// "Late by 30 days": overdue wording shared by lists, detail pages and cards.
export function lateLabel(n, t) {
  return `${t('Late by')} ${n} ${t(n === 1 ? 'day' : 'days')}`;
}
