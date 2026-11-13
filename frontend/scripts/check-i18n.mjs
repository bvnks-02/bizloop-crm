// Fails when a UI string passed to t() (or a label/placeholder/hint in the form and choice configs) has no French
// or Arabic translation. Run: npm run check:i18n. Allowed gaps (brand names, symbols) go in scripts/i18n-allow.json.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { AR, FR } from '../src/lib/i18n.core.js';
import { AR_AUDIT, FR_AUDIT } from '../src/lib/i18n.audit.js';
import { AR_EXTRA, FR_EXTRA } from '../src/lib/i18n.extra.js';

const dicts = { fr: { ...FR_EXTRA, ...FR, ...FR_AUDIT }, ar: { ...AR_EXTRA, ...AR, ...AR_AUDIT } };
const allow = new Set(JSON.parse(readFileSync(new URL('./i18n-allow.json', import.meta.url))));
const root = new URL('../src/', import.meta.url).pathname;
const files = [];
(function walk(d) {
  for (const f of readdirSync(d)) {
    const p = join(d, f);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(jsx?)$/.test(f) && !/i18n\./.test(f)) files.push(p);
  }
})(root);

const STR = String.raw`(['"])((?:\\.|(?!\1)[^\\\n])*)\1`;
const patterns = [new RegExp(String.raw`\bt\(\s*${STR}`, 'g'), new RegExp(String.raw`\b(?:label|placeholder|hint|emptyTitle|searchPlaceholder|subtitle):\s*${STR}`, 'g'),
  new RegExp(String.raw`\b(?:searchPlaceholder|emptyTitle|placeholder|title|subtitle|label)=${STR}`, 'g')];
const missing = new Map();
for (const file of files) {
  const src = readFileSync(file, 'utf8');
  for (const re of patterns) {
    for (const m of src.matchAll(re)) {
      const key = m[2].replace(/\\(['"])/g, '$1');
      if (!/[A-Za-z]{2}/.test(key) || allow.has(key)) continue;
      for (const lang of ['fr', 'ar']) {
        if (!dicts[lang][key]) {
          const k = `${lang}\t${key}`;
          if (!missing.has(k)) missing.set(k, file.replace(root, ''));
        }
      }
    }
  }
}
if (missing.size) {
  for (const [k, f] of missing) console.error(`missing ${k.split('\t')[0]}: ${JSON.stringify(k.split('\t')[1])}  (${f})`);
  console.error(`${missing.size} missing translation(s)`);
  process.exit(1);
}
console.log('i18n: every checked string has a French and Arabic translation');
