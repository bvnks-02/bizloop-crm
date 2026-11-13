import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { setFormatLocale } from './format';
import { AR_EXTRA, FR_EXTRA } from './i18n.extra';
import { AR_AUDIT, FR_AUDIT } from './i18n.audit';
import { AR, FR } from './i18n.core';

// English strings are the keys. Missing translations fall back to English.
const DICTS = { en: {}, fr: { ...FR_EXTRA, ...FR, ...FR_AUDIT }, ar: { ...AR_EXTRA, ...AR, ...AR_AUDIT } };
const KEY = 'bizloop.lang';
const I18nContext = createContext(null);

function initialLang() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved && DICTS[saved]) return saved;
  } catch { /* ignore */ }
  const nav = (navigator.language || 'en').slice(0, 2);
  return DICTS[nav] ? nav : 'en';
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(initialLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    setFormatLocale(lang);
  }, [lang]);

  const setLang = useCallback((l) => {
    if (!DICTS[l]) return;
    try { localStorage.setItem(KEY, l); } catch { /* ignore */ }
    setLangState(l);
  }, []);

  const t = useCallback((s) => (s && DICTS[lang][s]) || s, [lang]);
  const value = useMemo(() => ({ lang, setLang, t, dir: lang === 'ar' ? 'rtl' : 'ltr' }), [lang, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  return useContext(I18nContext);
}
