import { Component } from 'react';
import { useI18n } from '../lib/i18n';

// A page that crashes shows a recovery card instead of a white screen. After a deploy the old chunk names are gone:
// a failed dynamic import reloads the page once to pick up the new build (guarded so it cannot loop).
const STALE = /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i;
const KEY = 'bizloop.chunk-reload';

class Boundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) { return { error }; }

  componentDidCatch(error) {
    if (!STALE.test(String(error?.message || error))) return;
    try {
      if (Date.now() - Number(sessionStorage.getItem(KEY) || 0) > 60_000) {
        sessionStorage.setItem(KEY, String(Date.now()));
        window.location.reload();
      }
    } catch { /* storage blocked: show the card */ }
  }

  render() {
    if (!this.state.error) return this.props.children;
    const { t = (x) => x } = this.props;
    return (
      <div role="alert" className="mx-auto mt-24 max-w-md rounded-2xl border border-ink-200 bg-white p-8 text-center dark:border-ink-700 dark:bg-ink-900">
        <h1 className="font-display text-lg font-bold text-ink-900 dark:text-white">{t('Something went wrong')}</h1>
        <p className="mt-2 text-sm text-ink-500">{t('Reload the page. If it happens again, tell the administrator.')}</p>
        <button type="button" onClick={() => window.location.reload()} className="mt-5 h-11 rounded-lg bg-brand px-5 text-sm font-semibold text-white hover:bg-brand-dark">{t('Reload')}</button>
      </div>
    );
  }
}

export default function ErrorBoundary({ children }) {
  const { t } = useI18n();
  return <Boundary t={t}>{children}</Boundary>;
}
