/**
 * Self-hosted: there are no accounts. Every visitor is the instance owner.
 * Shape kept so existing call sites (`user`, `loading`) compile unchanged.
 */
import { createContext, useContext } from "react";
import type { AuthUser } from "../lib/api";

const LOCAL_USER = {
  id: 1,
  email: "local@localhost",
  name: "Local",
  plan: "selfhosted",
  role: "admin",
} as unknown as AuthUser;

export interface AuthCtx {
  user: AuthUser | null;
  loading: boolean;
  login: (...args: never[]) => Promise<void>;
  register: (...args: never[]) => Promise<void>;
  logout: () => Promise<void>;
}

const noop = async () => {};

export const AuthContext = createContext<AuthCtx>({
  user: LOCAL_USER,
  loading: false,
  login: noop,
  register: noop,
  logout: noop,
});

export function useAuthProvider(): AuthCtx {
  return { user: LOCAL_USER, loading: false, login: noop, register: noop, logout: noop };
}

export function useAuth(): AuthCtx {
  return useContext(AuthContext);
}
