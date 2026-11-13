// Browser smoke test (audit 2.6). Opens every main page as each demo role, in English and Arabic, on desktop and a
// phone, and fails on a page error, a console error, a blank page, or sideways scrolling on the phone.
// Needs a seeded scratch backend (backend/scripts/seed_demo.py) on :8000 and the Vite dev server on :5173.
//   npm i --no-save playwright-core && CHROME=/usr/bin/chromium node e2e/smoke.mjs [--lang ar] [--role ceo]
import { chromium } from 'playwright-core';

const API = process.env.API || 'http://127.0.0.1:8000/api';
const WEB = process.env.WEB || 'http://127.0.0.1:5173';
const arg = (name, dflt) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : dflt; };
const roles = arg('role', 'ceo,sales,cto,dev,hr').split(',');
const langs = arg('lang', 'en,ar').split(',');
const PAGES = {
  ceo: ['', 'leads', 'deals', 'quotes', 'invoices', 'accounts', 'contacts', 'projects', 'tasks', 'finance', 'finance/transactions', 'finance/commissions', 'team', 'audit-log', 'settings', 'profile'],
  sales: ['', 'leads', 'deals', 'quotes', 'invoices', 'accounts', 'contacts', 'tasks', 'profile'],
  cto: ['', 'projects', 'tasks', 'accounts', 'profile'],
  dev: ['', 'tasks', 'projects', 'profile'],
  hr: ['', 'team', 'tasks', 'profile'],
};
const json = (token, body, method = 'GET') => ({ method, headers: { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) }, body: body && JSON.stringify(body) });
let failures = 0;
const browser = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox'] });
for (const role of roles) {
  const tok = await (await fetch(`${API}/auth/login/`, json(null, { username: role, password: 'Demo-pass-2026' }, 'POST'))).json();
  if (!tok.access) { console.error(`FAIL ${role}: cannot sign in (seed the scratch DB first)`); failures += 1; continue; }
  for (const lang of langs) {
    await fetch(`${API}/auth/me/`, json(tok.access, { profile: { language: lang } }, 'PATCH'));
    for (const size of ['desktop', 'phone']) {
      const phone = size === 'phone';
      const ctx = await browser.newContext({ viewport: phone ? { width: 390, height: 844 } : { width: 1440, height: 900 }, isMobile: phone, hasTouch: phone });
      await ctx.addInitScript(([a, r]) => { localStorage.setItem('bizloop.access', a); localStorage.setItem('bizloop.refresh', r); }, [tok.access, tok.refresh]);
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', (e) => errors.push(`pageerror ${String(e).slice(0, 160)}`));
      page.on('console', (m) => { if (m.type() === 'error' && !/favicon|403|404/.test(m.text())) errors.push(`console ${m.text().slice(0, 160)}`); });
      for (const path of PAGES[role]) {
        errors.length = 0;
        await page.goto(`${WEB}/${path}`, { waitUntil: 'networkidle' }).catch(() => {});
        const text = (await page.locator('main, #root').first().innerText().catch(() => '')).trim();
        const hscroll = phone && await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
        const bad = [!text && 'blank page', hscroll && 'sideways scroll', ...errors].filter(Boolean);
        if (bad.length) { failures += 1; console.error(`FAIL ${role} ${lang} ${size} /${path}: ${bad.join(' | ')}`); }
      }
      await ctx.close();
    }
  }
}
await browser.close();
if (failures) { console.error(`${failures} failure(s)`); process.exit(1); }
console.log('smoke: all pages rendered cleanly');
