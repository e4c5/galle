import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import api from './api.js';

const ANONYMOUS = { username: null, is_authenticated: false };

const AuthContext = createContext({ user: ANONYMOUS, loaded: false, refresh: () => {} });

/** Loads /api/me/ once (which also sets the csrftoken cookie). */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(ANONYMOUS);
  const [loaded, setLoaded] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const me = await api.get('/api/me/');
      setUser(me && me.is_authenticated ? me : ANONYMOUS);
    } catch {
      setUser(ANONYMOUS);
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const value = useMemo(() => ({ user, loaded, refresh }), [user, loaded, refresh]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

/** True when the visitor may use write controls. */
export function useCanEdit() {
  return useAuth().user.is_authenticated;
}
