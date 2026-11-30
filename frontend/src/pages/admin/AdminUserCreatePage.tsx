import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { fieldErrors } from "../../api/client";
import { createUser } from "../../api/endpoints";
import { ROLE_LABEL, type ManagedUser, type ManagedUserInput } from "../../api/types";
import { PageHeader, Panel } from "../../components/ui";
import { PASSWORD_HINT } from "../account/passwordRules";
import { FieldBox, randomPassword, UserFields } from "./userForm";

const EMPTY: ManagedUserInput = {
  name: "",
  email: "",
  role: "general",
  account_status: "active",
  employment_type: null,
};

/** 管理員建立使用者：可指定角色（含維護人員與管理員）並設定初始密碼。 */
export default function AdminUserCreatePage() {
  const [form, setForm] = useState<ManagedUserInput>(EMPTY);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<{ user: ManagedUser; password: string } | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (password.length < 8) {
      setErrors({ password: "初始密碼至少需要 8 個字元。" });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      const user = await createUser({
        ...form,
        name: form.name.trim(),
        email: form.email.trim(),
        employment_type: form.role === "worker" ? form.employment_type : null,
        password,
      });
      setCreated({ user, password });
    } catch (err) {
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  if (created) {
    const { user } = created;
    return (
      <>
        <PageHeader title="使用者已建立" />
        <Panel>
          <p>
            已建立{ROLE_LABEL[user.role]} <strong>{user.name}</strong>（{user.email}），使用者編號 #{user.user_id}。
          </p>
          <div className="note note-info small" style={{ marginTop: 12 }}>
            初始密碼：<code className="mono">{created.password}</code>
            <br />
            請以安全的方式交給使用者，並提醒登入後到「個人資料」變更密碼。這組密碼離開此頁後就無法再查看。
          </div>
          <div className="btn-row" style={{ marginTop: 14 }}>
            <Link className="btn primary" to="/manage/users">
              回到使用者管理
            </Link>
            {user.role === "worker" && (
              <Link className="btn" to="/manage/workers">
                指定服務範圍
              </Link>
            )}
            <button
              className="btn"
              onClick={() => {
                setCreated(null);
                setForm(EMPTY);
                setPassword("");
              }}
            >
              繼續建立
            </button>
          </div>
        </Panel>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="建立使用者"
        description="建立任何角色的帳號；一般民眾也可以自行在註冊頁建立一般使用者帳號。"
        actions={
          <Link className="btn" to="/manage/users">
            返回列表
          </Link>
        }
      />
      <Panel>
        <form className="form" onSubmit={onSubmit} noValidate>
          <UserFields value={form} onChange={setForm} errors={errors} />

          <FieldBox label="初始密碼" required error={errors.password} hint={PASSWORD_HINT}>
            <div className="input-with-actions">
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                required
              />
              <button type="button" className="btn small" onClick={() => setShowPassword((v) => !v)}>
                {showPassword ? "隱藏" : "顯示"}
              </button>
              <button
                type="button"
                className="btn small"
                onClick={() => {
                  setPassword(randomPassword());
                  setShowPassword(true);
                }}
              >
                產生隨機密碼
              </button>
            </div>
          </FieldBox>

          {errors._form && <p className="error small">{errors._form}</p>}
          <div className="btn-row">
            <button className="btn primary" disabled={busy || !form.name.trim() || !form.email.trim() || !password}>
              {busy ? "建立中…" : "建立使用者"}
            </button>
            <Link className="btn" to="/manage/users">
              取消
            </Link>
          </div>
        </form>
      </Panel>
    </>
  );
}
