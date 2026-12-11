import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { apiRequest, ssoGatewayLogin, ssoGatewayLogout, tokenStorage } from '../api/client';
import { clearPersistedAppState } from '../hooks/usePersistedState';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [initializing, setInitializing] = useState(true);

  const loadMe = useCallback(async () => {
    try {
      // Industry-standard BFF SSO: checks HttpOnly cookie automatically via Gateway even when localStorage is empty
      const me = await apiRequest('/auth/me');
      setUser(me);
    } catch {
      tokenStorage.clear();
      setUser(null);
    } finally {
      setInitializing(false);
    }
  }, []);

  useEffect(() => {
    loadMe();
  }, [loadMe]);

  const login = useCallback(async (email, password) => {
    try {
      // Primary: Centralized OIDC RS256 + BFF HttpOnly Cookie SSO (zero tokens stored in localStorage)
      await ssoGatewayLogin(email, password);
      tokenStorage.clear();
      const me = await apiRequest('/auth/me');
      setUser(me);
      return me;
    } catch (err) {
      // Fallback to local service login only when Identity Provider is unavailable (503/404)
      if (err?.status === 503 || err?.status === 404) {
        const tokens = await apiRequest('/auth/login', {
          method: 'POST',
          body: { email, password },
          auth: false,
        });
        tokenStorage.setTokens(tokens.access_token, tokens.refresh_token);
        const me = await apiRequest('/auth/me');
        setUser(me);
        return me;
      }
      throw err;
    }
  }, []);

  const logout = useCallback(async () => {
    const refresh = tokenStorage.getRefresh();
    try {
      await ssoGatewayLogout();
      if (refresh) {
        await apiRequest('/auth/logout', {
          method: 'POST',
          body: { refresh_token: refresh },
          auth: false,
        });
      }
    } catch {
      // Ignore network errors during logout
    } finally {
      tokenStorage.clear();
      clearPersistedAppState();
      setUser(null);
    }
  }, []);

  const permissionsSet = useMemo(
    () => new Set(user?.permissions || []),
    [user?.permissions]
  );

  const hasPermission = useCallback(
    (code) => permissionsSet.has(code) || permissionsSet.has('*'),
    [permissionsSet]
  );

  const value = useMemo(
    () => ({
      user,
      initializing,
      isAuthenticated: Boolean(user),
      login,
      logout,
      refreshMe: loadMe,
      hasPermission,
    }),
    [user, initializing, login, logout, loadMe, hasPermission]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
