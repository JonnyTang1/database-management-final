import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";

import { errorMessage } from "../api/client";
import { safeNext, useAuth } from "../auth";

/**
 * 系統唯一的登入頁：業務頁面與 Django 管理後台（/admin/login/ 會導向這裡）共用。
 * 登入後回到 ?next= 指定的頁面；管理後台不屬於 SPA，需整頁跳轉。
 */
export default function LoginPage() {
  const { user, loading, login, logout } = useAuth();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const toAdmin = next.startsWith("/admin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const adminReady = Boolean(user?.is_staff && toAdmin);
  useEffect(() => {
    if (adminReady) window.location.replace(next);
  }, [adminReady, next]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  if (loading) return null;
  if (user && !toAdmin) return <Navigate to={next} replace />;

  return (
    <div className="login-screen">
      <div className="login-box">
        <h1 className="login-title">路樹維護系統</h1>
        <p className="login-subtitle muted">{toAdmin ? "登入管理後台" : "請以電子郵件登入"}</p>

        {user && toAdmin && !user.is_staff ? (
          <div className="card login-card">
            <p className="error">帳號「{user.email}」沒有管理後台的權限。</p>
            <div className="login-actions">
              <button className="btn primary block" onClick={() => logout()}>
                改用其他帳號登入
              </button>
              <Link className="btn block" to="/">
                回到首頁
              </Link>
            </div>
          </div>
        ) : user && toAdmin ? (
          <p className="muted center">前往管理後台…</p>
        ) : (
          <form className="card form login-card" onSubmit={onSubmit}>
            <label>
              電子郵件
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="username"
                autoFocus
                required
              />
            </label>
            <label>
              密碼
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
            </label>
            {error && <p className="error">{error}</p>}
            <button className="btn primary block" disabled={busy}>
              {busy ? "登入中…" : "登入"}
            </button>
          </form>
        )}

        <p className="center small">
          <Link to="/">回到首頁</Link>
        </p>
      </div>
    </div>
  );
}
