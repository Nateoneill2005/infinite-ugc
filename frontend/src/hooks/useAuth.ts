/**
 * Auth context — stores user + token, provides login/register/logout.
 * Tries silent refresh on mount. Dispatches "ds:auth:expired" on 401.
 */
import { createContext, useContext, useCallback, useEffect, useState } from "react";
import {
  authApi,
  setAccessToken,
  clearAccessToken,
  type AuthUser,
} from "../lib/api";

export interface AuthCtx {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name?: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthCtx>({
  user: null,
  loading: true,
  login: async () => {},
  register: async () => {},
  logout: async () => {},
});

export function useAuthProvider(): AuthCtx {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  // Try silent refresh on mount
  useEffect(() => {
    (async () => {
      try {
        const token = await authApi.refresh();
        if (token) {
          const me = await authApi.me();
          setUser(me);
        }
      } catch {
        /* no valid refresh token */
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  // Listen for expired events from api.ts
  useEffect(() => {
    const handler = () => {
      setUser(null);
      clearAccessToken();
    };
    window.addEventListener("ds:auth:expired", handler);
    return () => window.removeEventListener("ds:auth:expired", handler);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const { token, user: u } = await authApi.login(email, password);
    setAccessToken(token);
    setUser(u);
  }, []);

  const register = useCallback(
    async (email: string, password: string, name = "") => {
      const { token, user: u } = await authApi.register(email, password, name);
      setAccessToken(token);
      setUser(u);
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      /* best-effort */
    }
    clearAccessToken();
    setUser(null);
  }, []);

  return { user, loading, login, register, logout };
}

export function useAuth(): AuthCtx {
  return useContext(AuthContext);
}
