import { useState, type FormEvent } from "react";

import { fieldErrors } from "../../api/client";
import { changeMyPassword, updateMyProfile } from "../../api/endpoints";
import { ACCOUNT_STATUS_LABEL, ROLE_LABEL } from "../../api/types";
import { useAuth } from "../../auth";
import { DetailList, PageHeader, Panel, SuccessNote } from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { checkPassword, PASSWORD_HINT } from "./passwordRules";

/** 個人資料：修改姓名、電子郵件與密碼。角色與帳號狀態由管理員設定。 */
export default function ProfilePage() {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <>
      <PageHeader title="個人資料" description="修改顯示名稱、登入用的電子郵件與密碼。角色與帳號狀態需由管理員調整。" />
      <div className="split">
        <div className="stack">
          <ProfileForm />
          <PasswordForm />
        </div>
        <Panel className="sticky">
          <h2>帳號資訊</h2>
          <div style={{ marginTop: 12 }}>
            <DetailList
              items={[
                { label: "使用者編號", value: `#${user.user_id}` },
                { label: "角色", value: ROLE_LABEL[user.role] },
                { label: "帳號狀態", value: ACCOUNT_STATUS_LABEL[user.account_status] },
                { label: "上次登入", value: user.last_login ? formatDateTime(user.last_login) : "—" },
              ]}
            />
          </div>
        </Panel>
      </div>
    </>
  );
}

function ProfileForm() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user!.name);
  const [email, setEmail] = useState(user!.email);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const changed = name.trim() !== user!.name || email.trim().toLowerCase() !== user!.email;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors({});
    setDone(null);
    try {
      const res = await updateMyProfile({ name: name.trim(), email: email.trim() });
      setUser(res.user);
      setName(res.user.name);
      setEmail(res.user.email);
      setDone("個人資料已更新。");
    } catch (err) {
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
      <h2>基本資料</h2>
      <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
        <label className="field">
          <span className="field-label">姓名</span>
          <input value={name} maxLength={50} onChange={(e) => setName(e.target.value)} autoComplete="name" required />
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
          {errors.email ? (
            <span className="field-error">{errors.email}</span>
          ) : (
            <span className="field-hint">下次登入請使用新的電子郵件。</span>
          )}
        </label>
        {errors._form && <p className="error small">{errors._form}</p>}
        {done && <SuccessNote message={done} />}
        <div className="btn-row">
          <button className="btn primary" disabled={busy || !changed || !name.trim() || !email.trim()}>
            {busy ? "儲存中…" : "儲存變更"}
          </button>
        </div>
      </form>
    </Panel>
  );
}

function PasswordForm() {
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setDone(null);
    const problem = checkPassword(password, confirm);
    if (problem) {
      setErrors({ [password !== confirm && password.length >= 8 ? "confirm" : "new_password"]: problem });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await changeMyPassword({ current_password: current, new_password: password });
      setCurrent("");
      setPassword("");
      setConfirm("");
      setDone("密碼已更新，其他裝置上的登入將會失效。");
    } catch (err) {
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
      <h2>變更密碼</h2>
      <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit} noValidate>
        <label className="field">
          <span className="field-label">目前的密碼</span>
          <input
            type="password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            autoComplete="current-password"
            required
          />
          {errors.current_password && <span className="field-error">{errors.current_password}</span>}
        </label>
        <div className="field-row">
          <label className="field">
            <span className="field-label">新密碼</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              required
            />
            {errors.new_password && <span className="field-error">{errors.new_password}</span>}
          </label>
          <label className="field">
            <span className="field-label">確認新密碼</span>
            <input
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password"
              required
            />
            {errors.confirm && <span className="field-error">{errors.confirm}</span>}
          </label>
        </div>
        <span className="field-hint">{PASSWORD_HINT}</span>
        {errors._form && <p className="error small">{errors._form}</p>}
        {done && <SuccessNote message={done} />}
        <div className="btn-row">
          <button className="btn primary" disabled={busy || !current || !password || !confirm}>
            {busy ? "更新中…" : "更新密碼"}
          </button>
        </div>
      </form>
    </Panel>
  );
}
