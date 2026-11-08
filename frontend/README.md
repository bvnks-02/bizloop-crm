# Bizloop CRM — web app

React 18 + Vite + Tailwind single-page app for the Bizloop CRM. Talks to the Django API in `../backend` under `/api`.

```bash
npm install
npm run dev      # http://localhost:5173, proxies /api to http://localhost:8000
npm run lint
npm run build    # dist/, served by nginx in production (see Dockerfile and nginx.conf)
```

- `src/lib/` — API client (JWT + refresh), auth, i18n (English / Français / العربية with right-to-left), formatting, enums, form configs
- `src/components/ui/` — UI kit, `Form` (config-driven forms and modals), `DataTable` (search, filters, pagination, CSV)
- `src/components/` — layout, quick-add, voice input, task board, timeline, charts
- `src/pages/` — one folder per area (crm, sales, delivery, finance, admin); every route is lazy-loaded

Brand: violet `#7C3AED`, amber `#F59E0B`, midnight `#0F1026`; Space Grotesk headings, Inter body.
