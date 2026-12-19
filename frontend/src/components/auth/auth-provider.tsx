"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { apiRequest } from "@/lib/api/client";
import { readMemoryToken, writeMemoryToken, type SessionState } from "@/lib/auth";

type AuthContextValue = SessionState & {
  ready: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

type SessionResponse = {
  authenticated?: boolean;
  username?: string | null;
  access_token?: string;
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [username, setUsername] = useState<string | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);

  const applySession = useCallback((payload: SessionResponse | null) => {
    const token = payload?.access_token ?? readMemoryToken();
    const nextAuthenticated = Boolean(payload?.authenticated ?? payload?.username);
    setAuthenticated(nextAuthenticated);
    setUsername(payload?.username ?? null);
    setAccessToken(token);
    writeMemoryToken(nextAuthenticated ? token : null);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const session = await apiRequest<SessionResponse>("/auth/session");
        if (cancelled) {
          return;
        }
        if (session.authenticated) {
          const me = await apiRequest<SessionResponse>("/auth/me");
          if (!cancelled) {
            applySession({ authenticated: true, username: me.username, access_token: me.access_token });
          }
        } else if (!cancelled) {
          applySession({ authenticated: false, username: null });
        }
      } catch {
        if (!cancelled) {
          applySession({ authenticated: false, username: null });
        }
      } finally {
        if (!cancelled) {
          setReady(true);
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [applySession]);

  const login = useCallback(
    async (nextUsername: string, password: string) => {
      const payload = await apiRequest<SessionResponse>("/auth/login", {
        method: "POST",
        body: { username: nextUsername, password },
      });
      applySession({
        authenticated: true,
        username: payload.username ?? nextUsername,
        access_token: payload.access_token,
      });
    },
    [applySession],
  );

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } finally {
      applySession({ authenticated: false, username: null });
    }
  }, [applySession]);

  const value = useMemo(
    () => ({ ready, authenticated, username, accessToken, login, logout }),
    [ready, authenticated, username, accessToken, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return value;
}
