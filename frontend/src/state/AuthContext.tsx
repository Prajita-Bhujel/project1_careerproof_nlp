import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import * as api from "../api/client";
import type { Session, User } from "../api/types";

/**
 * Who is using the app: a guest (one CV) or a signed-in user (multiple saved CVs).
 * The server is the authority on both; this only mirrors /api/auth/session so the
 * interface can show the right options. Restrictions are enforced by the API.
 */
interface AuthContextValue {
  session: Session | null;
  user: User | null;
  loading: boolean;
  refresh: () => Promise<void>;
  login: (email: string, password: string) => Promise<User>;
  register: (name: string, email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const GUEST_SESSION: Session = {
  user: null,
  guest: { cv_limit: 1, cv_used: false },
  limits: { max_cvs_per_user: 20 },
  database: { available: true, mode: "unknown" },
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      setSession(await api.getSession());
    } catch {
      setSession((s) => s ?? GUEST_SESSION);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(
    async (email: string, password: string) => {
      const { user } = await api.login(email, password);
      await refresh();
      return user;
    },
    [refresh],
  );

  const register = useCallback(
    async (name: string, email: string, password: string) => {
      const { user } = await api.register(name, email, password);
      await refresh();
      return user;
    },
    [refresh],
  );

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      await refresh();
    }
  }, [refresh]);

  const value = useMemo(
    () => ({ session, user: session?.user ?? null, loading, refresh, login, register, logout }),
    [session, loading, refresh, login, register, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** For components rendered outside the provider (tests): a guest with no account. */
export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext);
}
