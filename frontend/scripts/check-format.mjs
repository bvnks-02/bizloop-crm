// Checks src/lib/format.js against the fixture shared with the backend (audit 1.6). Run: npm run check:format
import { readFileSync } from 'node:fs';
import { documentTotals, formatMoney } from '../src/lib/format.js';

const fixture = JSON.parse(readFileSync(new URL('../../backend/tests/fixtures/money_format.json', import.meta.url)));
let failed = 0;
const check = (got, want, what) => {
  if (JSON.stringify(got) !== JSON.stringify(want)) { failed += 1; console.error(`FAIL ${what}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); }
};
for (const [v, want] of fixture.full) check(formatMoney(v), want, `full ${v}`);
for (const [v, want] of fixture.compact) check(formatMoney(v, { compact: true }), want, `compact ${v}`);
for (const [lines, discount, rate, want] of fixture.lines) {
  const t = documentTotals(lines.map(([quantity, unit_price]) => ({ quantity, unit_price })), discount, rate);
  check([t.subtotal, t.tax, t.total], want, `lines ${JSON.stringify(lines)}`);
}
// Numbers (not strings) must round like the server's Decimal(str(value)).
check(formatMoney(1.005), '1,01 DA', 'number 1.005');
check(formatMoney(0.1 + 0.2), '0,30 DA', 'number 0.1+0.2');
if (failed) { console.error(`${failed} format check(s) failed`); process.exit(1); }
console.log('money format: all checks passed');
