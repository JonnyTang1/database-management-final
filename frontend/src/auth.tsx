import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { api, ensureCsrf } from "./api/client";
import type { Role, User } from "./api/types";

export type { Role, User };

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<{ user: User | null }>("/auth/me/")
      .then((res) => setUser(res.user))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    await ensureCsrf();
    const res = await api.post<{ user: User }>("/auth/login/", { email, password });
    setUser(res.user);
  }, []);

  const logout = useCallback(async () => {
    await ensureCsrf();
    await api.post("/auth/logout/");
    setUser(null);
  }, []);

  return <AuthContext.Provider value={{ user, loading, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** 只允許站內相對路徑，避免 open redirect。 */
export function safeNext(next: string | null, fallback = "/"): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : fallback;
}

/**
 * 需要登入的頁面：未登入時導向登入頁，登入後回到原頁面。
 * 帶 `roles` 時另外檢查角色；權限不足顯示說明而不是導回首頁，
 * 讓使用者知道是權限問題而非連結失效。
 */
export function RequireAuth({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <p className="muted">載入中…</p>;

  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  if (roles && !roles.includes(user.role)) {
    return (
      <section className="empty">
        <p className="empty-title">沒有存取這個頁面的權限</p>
        <p className="muted small">這個頁面僅開放給特定角色使用，目前登入的帳號無法檢視。</p>
      </section>
    );
  }

  return <>{children}</>;
}
