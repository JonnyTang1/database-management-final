import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";

import { errorMessage, USE_MOCK } from "../api/client";
import { DEMO_ACCOUNTS } from "../api/mock/accounts";
import { safeNext, useAuth } from "../auth";

/**
 * 系統唯一的登入頁：業務頁面與 Django 管理後台（/admin/login/ 會導向這裡）共用。
 * 登入後回到 ?next= 指定的頁面；管理後台不屬於 SPA，需整頁跳轉。
 */
export default function LoginPage() {
  const { user, loading, login, logout } = useAuth();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const toAdmin = next.startsWith("/admin/");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const adminReady = Boolean(user?.is_staff && toAdmin);
  useEffect(() => {
    if (adminReady) window.location.replace(next);
  }, [adminReady, next]);

  async function submit(nextEmail: string, nextPassword: string) {
    setBusy(true);
    setError(null);
    try {
      await login(nextEmail, nextPassword);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void submit(email, password);
  }

  if (loading) return null;
  if (user && !toAdmin) return <Navigate to={next} replace />;

  return (
    <div className="login-screen">
      <div className="login-box">
        <div className="login-logo" aria-hidden="true">
          🌳
        </div>
        <h1 className="login-title">路樹維護系統</h1>
        <p className="login-subtitle">{toAdmin ? "登入資料後台" : "請以電子郵件登入"}</p>

        {user && toAdmin && !user.is_staff ? (
          <div className="card login-card">
            <p className="error">帳號「{user.email}」沒有資料後台的權限。</p>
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
          <p className="muted center">前往資料後台…</p>
        ) : (
          <>
            <form className="card form login-card" onSubmit={onSubmit}>
              <label className="field">
                <span className="field-label">電子郵件</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="username"
                  autoFocus
                  required
                />
              </label>
              <label className="field">
                <span className="field-label">密碼</span>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </label>
              {error && <p className="error small">{error}</p>}
              <button className="btn primary block" disabled={busy}>
                {busy ? "登入中…" : "登入"}
              </button>
            </form>

            {(USE_MOCK || import.meta.env.DEV) && (
              <div className="demo-accounts">
                <p>示範帳號（密碼皆為 demo1234，點一下直接登入）</p>
                <ul className="demo-list">
                  {DEMO_ACCOUNTS.map((account) => (
                    <li key={account.email}>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setEmail(account.email);
                          setPassword(account.password);
                          void submit(account.email, account.password);
                        }}
                      >
                        <span>{account.email}</span>
                        <span className="demo-role">{account.label}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}

        {!toAdmin && !user && (
          <p className="center small">
            還沒有帳號？
            <Link to={next === "/" ? "/register" : `/register?next=${encodeURIComponent(next)}`}>免費註冊</Link>
          </p>
        )}
        <p className="center small">
          <Link to="/">回到首頁</Link>
        </p>
      </div>
    </div>
  );
}
