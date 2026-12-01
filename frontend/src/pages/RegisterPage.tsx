import { useState, type FormEvent } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";

import { fieldErrors } from "../api/client";
import { safeNext, useAuth } from "../auth";
import { checkPassword, PASSWORD_HINT } from "./account/passwordRules";

/**
 * 公開註冊頁：任何人都能建立一般使用者帳號，成功後直接登入。
 * 維護人員與管理員帳號只能由管理員在「使用者管理」建立。
 */
export default function RegisterPage() {
  const { user, loading, register } = useAuth();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const problem = checkPassword(password, confirm);
    if (problem) {
      setErrors({ [password !== confirm && password.length >= 8 ? "confirm" : "password"]: problem });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await register({ name: name.trim(), email: email.trim(), password });
    } catch (err) {
      setErrors(fieldErrors(err));
      setBusy(false);
    }
  }

  if (loading) return null;
  if (user) return <Navigate to={next} replace />;

  const loginLink = next === "/" ? "/login" : `/login?next=${encodeURIComponent(next)}`;

  return (
    <div className="login-screen">
      <div className="login-box">
        <div className="login-logo" aria-hidden="true">
          🌳
        </div>
        <h1 className="login-title">建立帳號</h1>
        <p className="login-subtitle">註冊後即可追蹤回報進度、申請認養路樹與提出種樹許願</p>

        <form className="card form login-card" onSubmit={onSubmit} noValidate>
          <label className="field">
            <span className="field-label">姓名</span>
            <input
              type="text"
              value={name}
              maxLength={50}
              onChange={(e) => setName(e.target.value)}
              autoComplete="name"
              autoFocus
              required
            />
            {errors.name && <span className="field-error">{errors.name}</span>}
          </label>
          <label className="field">
            <span className="field-label">電子郵件</span>
            <input
              type="email"
              value={email}
              maxLength={100}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              required
            />
            {errors.email && <span className="field-error">{errors.email}</span>}
          </label>
          <label className="field">
            <span className="field-label">密碼</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              required
            />
            {errors.password ? (
              <span className="field-error">{errors.password}</span>
            ) : (
              <span className="field-hint">{PASSWORD_HINT}</span>
            )}
          </label>
          <label className="field">
            <span className="field-label">確認密碼</span>
            <input
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password"
              required
            />
            {errors.confirm && <span className="field-error">{errors.confirm}</span>}
          </label>
          {errors._form && <p className="error small">{errors._form}</p>}
          <button className="btn primary block" disabled={busy || !name.trim() || !email.trim() || !password}>
            {busy ? "建立中…" : "註冊並登入"}
          </button>
        </form>

        <p className="center small">
          已經有帳號了？<Link to={loginLink}>登入</Link>
        </p>
        <p className="center small">
          <Link to="/">回到首頁</Link>
        </p>
      </div>
    </div>
  );
}
