"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, onSessionChange, refreshSession, setAccessToken } from "./api";
import type { Session, User } from "./types";

interface AuthState {
  user: User | null;
  /** True until the first silent refresh has settled. */
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  signup: (body: {
    name: string;
    email: string;
    password: string;
    organization?: string;
    consent: boolean;
  }) => Promise<User>;
  logout: () => Promise<void>;
  setUser: (u: User) => void;
}

const AuthContext = createContext<AuthState | null>(null);

function hasSessionCookie() {
  return typeof document !== "undefined" && document.cookie.includes("ma_session=1");
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const off = onSessionChange((s) => setUser(s?.user ?? null));
    if (process.env.NEXT_PUBLIC_DEMO_MODE !== "true" && hasSessionCookie()) refreshSession().finally(() => setLoading(false));
    else setLoading(false);
    return () => {
      off();
    };
  }, []);

  const accept = useCallback((s: Session) => {
    setAccessToken(s.access_token);
    setUser(s.user);
    return s.user;
  }, []);

  const login = useCallback(
    async (email: string, password: string) =>
      accept(await api<Session>("/auth/login", { method: "POST", json: { email, password } })),
    [accept],
  );

  const signup = useCallback<AuthState["signup"]>(
    async (body) => accept(await api<Session>("/auth/signup", { method: "POST", json: body })),
    [accept],
  );

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, signup, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
