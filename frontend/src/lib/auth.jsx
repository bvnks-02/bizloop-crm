import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, clearTokens, hasSession, login as apiLogin, setLogoutHandler } from './api';
import { useI18n } from './i18n';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const qc = useQueryClient();
  const { setLang } = useI18n();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(hasSession());

  const loadMe = useCallback(async () => {
    const me = await api.get('/auth/me/');
    setUser(me);
    if (me?.profile?.language) setLang(me.profile.language);
    document.documentElement.classList.toggle('dark', Boolean(me?.profile?.dark_mode));
    return me;
  }, [setLang]);

  const logout = useCallback(() => {
    clearTokens();
    setUser(null);
    qc.clear();
  }, [qc]);

  useEffect(() => {
    setLogoutHandler(() => { setUser(null); qc.clear(); });
    if (hasSession()) {
      loadMe().catch(() => logout()).finally(() => setLoading(false));
    }
  }, [loadMe, logout, qc]);

  const login = useCallback(async (username, password) => {
    await apiLogin(username, password);
    return loadMe();
  }, [loadMe]);

  const value = useMemo(() => ({
    user, loading, login, logout, refresh: loadMe,
    can: (perm) => Boolean(user?.permissions?.[perm]),
    role: user?.role,
  }), [user, loading, login, logout, loadMe]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
