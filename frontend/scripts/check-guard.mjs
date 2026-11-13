// Ratchet guard (audit 2.6): raw <button> and hard-coded hex colours outside components/ui may not increase.
// Lower the numbers in scripts/guard-baseline.json whenever you remove some. Run: npm run check:guard
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const root = new URL('../src/', import.meta.url).pathname;
const base = JSON.parse(readFileSync(new URL('./guard-baseline.json', import.meta.url)));
const count = { rawButtons: 0, hexColours: 0 };
(function walk(d) {
  for (const f of readdirSync(d)) {
    const p = join(d, f);
    if (statSync(p).isDirectory()) { if (!p.endsWith('components/ui')) walk(p); continue; }
    if (!/\.jsx$/.test(f)) continue;
    const src = readFileSync(p, 'utf8');
    count.rawButtons += (src.match(/<button\b/g) || []).length;
    count.hexColours += (src.match(/#[0-9a-fA-F]{6}\b/g) || []).length;
  }
})(root);
let bad = 0;
for (const [k, v] of Object.entries(count)) {
  if (v > base[k]) { bad += 1; console.error(`${k}: ${v} > baseline ${base[k]} — use a primitive from components/ui or a design token`); }
  else if (v < base[k]) console.log(`${k}: ${v} < baseline ${base[k]} — lower scripts/guard-baseline.json`);
}
if (bad) process.exit(1);
console.log('guard: no new raw buttons or hex colours');
