import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { api, ensureCsrf } from "./api/client";

export type Role = "general" | "worker" | "admin";

export interface User {
  user_id: number;
  name: string;
  email: string;
  role: Role;
  /** role === "admin"，可進入 Django 管理後台 */
  is_staff: boolean;
}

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

/** 頁面或選單項目需要的權限。 */
export type Access = "public" | "user" | "staff";

export function hasAccess(user: User | null, access: Access): boolean {
  if (access === "public") return true;
  if (!user) return false;
  return access === "user" || user.is_staff;
}

/** 只允許站內相對路徑，避免 open redirect。 */
export function safeNext(next: string | null, fallback = "/"): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : fallback;
}

/** 需要登入的頁面：未登入時導向自訂登入頁，登入後回到原頁面。 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <p className="muted">載入中…</p>;
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <>{children}</>;
}
