import { createContext, type ReactNode, useCallback, useEffect, useMemo, useState } from 'react';

import { type User, getMe, login as loginRequest } from '../api/auth';
import { ApiError } from '../api/client';
import { clearSession, loadSession, saveSession } from './session';

export interface AuthState {
  status: 'loading' | 'anonymous' | 'authenticated';
  user: User | null;
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  /** Call when the API answers 401: the token expired or was revoked. */
  handleUnauthorized: () => void;
}

// eslint-disable-next-line react-refresh/only-export-components
export const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => loadSession()?.token ?? null);
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(token !== null);

  const logout = useCallback(() => {
    clearSession();
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    if (token === null) return undefined;
    const controller = new AbortController();
    getMe(token, controller.signal)
      .then(setUser)
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) logout();
      })
      .finally(() => {
        if (!controller.signal.aborted) setChecking(false);
      });
    return () => controller.abort();
  }, [token, logout]);

  const login = useCallback(async (email: string, password: string) => {
    const response = await loginRequest(email, password);
    const user = await getMe(response.access_token);
    saveSession(response.access_token, response.expires_in);
    setUser(user);
    setToken(response.access_token);
    setChecking(false);
  }, []);

  const value = useMemo<AuthState>(() => {
    let status: AuthState['status'] = 'anonymous';
    if (token !== null && (checking || user === null)) status = 'loading';
    if (token !== null && user !== null) status = 'authenticated';
    if (token !== null && !checking && user === null) status = 'anonymous';
    return { status, user, token, login, logout, handleUnauthorized: logout };
  }, [checking, login, logout, token, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
