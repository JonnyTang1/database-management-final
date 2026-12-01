import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { fieldErrors } from "../../api/client";
import { listUsers, resetUserPassword, updateUser } from "../../api/endpoints";
import {
  ACCOUNT_STATUS_LABEL,
  EMPLOYMENT_TYPE_LABEL,
  ROLE_LABEL,
  type AccountStatus,
  type ManagedUser,
  type ManagedUserInput,
  type Role,
} from "../../api/types";
import { useAuth } from "../../auth";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  Modal,
  Pager,
  PageHeader,
  Pill,
  Segmented,
  SuccessNote,
  TableWrap,
  Toolbar,
} from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { useAction, useAsync, useDebounced } from "../../lib/hooks";
import { PASSWORD_HINT } from "../account/passwordRules";
import { FieldBox, randomPassword, ROLE_TONE, STATUS_TONE, UserFields } from "./userForm";

const PAGE_SIZE = 20;

/** 使用者管理（管理員）：查詢、編輯角色與狀態、停用 / 啟用、重設密碼。帳號不刪除，改以停用保留歷史紀錄。 */
export default function AdminUsersPage() {
  const { user: me } = useAuth();
  const [role, setRole] = useState<Role | "">("");
  const [status, setStatus] = useState<AccountStatus | "">("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<ManagedUser | null>(null);
  const [resetting, setResetting] = useState<ManagedUser | null>(null);
  const debouncedSearch = useDebounced(search);
  const action = useAction();

  const users = useAsync(
    () => listUsers({ role, account_status: status, search: debouncedSearch, page, page_size: PAGE_SIZE }),
    [role, status, debouncedSearch, page],
  );

  function toggleStatus(u: ManagedUser) {
    const next: AccountStatus = u.account_status === "active" ? "disabled" : "active";
    if (next === "disabled" && !window.confirm(`確定要停用 ${u.name}（${u.email}）嗎？停用後將無法登入，歷史紀錄會保留。`)) {
      return;
    }
    void action
      .run(() => updateUser(u.user_id, { account_status: next }), `已${next === "active" ? "啟用" : "停用"} ${u.name}`)
      .then((ok) => ok && users.reload());
  }

  return (
    <>
      <PageHeader
        title="使用者管理"
        description="管理所有帳號的角色與狀態。帳號不會刪除，不再使用時請停用，以保留回報、認養與維護紀錄。"
        actions={
          <Link className="btn primary" to="/manage/users/new">
            建立使用者
          </Link>
        }
      />

      <Toolbar>
        <Segmented<Role | "">
          value={role}
          onChange={(v) => {
            setRole(v);
            setPage(1);
          }}
          options={[
            { value: "", label: "全部" },
            { value: "general", label: ROLE_LABEL.general },
            { value: "worker", label: ROLE_LABEL.worker },
            { value: "admin", label: ROLE_LABEL.admin },
          ]}
        />
        <Field label="帳號狀態">
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as AccountStatus | "");
              setPage(1);
            }}
          >
            <option value="">全部</option>
            {Object.entries(ACCOUNT_STATUS_LABEL).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        <Field label="關鍵字">
          <input
            type="search"
            value={search}
            placeholder="姓名、電子郵件或編號"
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            style={{ minWidth: 220 }}
          />
        </Field>
      </Toolbar>

      {action.error && <ErrorNote message={action.error} />}
      {action.done && <SuccessNote message={action.done} />}

      <AsyncBlock state={users} empty={<EmptyState title="沒有符合條件的使用者" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的使用者" hint="試著放寬篩選條件或改用其他關鍵字。" />
          ) : (
            <>
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>編號</th>
                      <th>姓名</th>
                      <th>角色</th>
                      <th>狀態</th>
                      <th>上次登入</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((u) => {
                      const isMe = u.user_id === me?.user_id;
                      return (
                        <tr key={u.user_id}>
                          <td className="num">#{u.user_id}</td>
                          <td className="wrap">
                            {u.name}
                            {isMe && <span className="muted small">（你）</span>}
                            <span className="sub">{u.email}</span>
                          </td>
                          <td>
                            <Pill tone={ROLE_TONE[u.role]}>{ROLE_LABEL[u.role]}</Pill>
                            {u.employment_type && (
                              <span className="sub">{EMPLOYMENT_TYPE_LABEL[u.employment_type]}</span>
                            )}
                          </td>
                          <td>
                            <Pill tone={STATUS_TONE[u.account_status]}>{ACCOUNT_STATUS_LABEL[u.account_status]}</Pill>
                          </td>
                          <td className="nowrap small">
                            {u.last_login ? formatDateTime(u.last_login) : <span className="muted">從未登入</span>}
                          </td>
                          <td className="actions">
                            <div>
                              <button className="btn small" onClick={() => setEditing(u)}>
                                編輯
                              </button>
                              <button className="btn small" onClick={() => setResetting(u)}>
                                重設密碼
                              </button>
                              {!isMe && (
                                <button
                                  className={`btn small${u.account_status === "active" ? " danger" : ""}`}
                                  disabled={action.busy}
                                  onClick={() => toggleStatus(u)}
                                >
                                  {u.account_status === "active" ? "停用" : "啟用"}
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </TableWrap>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>

      {editing && (
        <EditUserModal
          user={editing}
          isMe={editing.user_id === me?.user_id}
          onClose={() => setEditing(null)}
          onDone={(u) => {
            setEditing(null);
            action.reset();
            users.reload();
            void action.run(async () => undefined, `已更新 ${u.name} 的資料`);
          }}
        />
      )}
      {resetting && <ResetPasswordModal user={resetting} onClose={() => setResetting(null)} />}
    </>
  );
}

function EditUserModal({
  user,
  isMe,
  onClose,
  onDone,
}: {
  user: ManagedUser;
  isMe: boolean;
  onClose: () => void;
  onDone: (user: ManagedUser) => void;
}) {
  const [form, setForm] = useState<ManagedUserInput>({
    name: user.name,
    email: user.email,
    role: user.role,
    account_status: user.account_status,
    employment_type: user.employment_type,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors({});
    // 只送出有變更的欄位
    const body: Partial<ManagedUserInput> = {};
    if (form.name.trim() !== user.name) body.name = form.name.trim();
    if (form.email.trim().toLowerCase() !== user.email) body.email = form.email.trim();
    if (form.role !== user.role) body.role = form.role;
    if (form.account_status !== user.account_status) body.account_status = form.account_status;
    if (form.role === "worker" && form.employment_type !== user.employment_type) {
      body.employment_type = form.employment_type;
    }
    try {
      onDone(Object.keys(body).length ? await updateUser(user.user_id, body) : user);
    } catch (err) {
      setErrors(fieldErrors(err));
      setBusy(false);
    }
  }

  return (
    <Modal title={`編輯使用者 #${user.user_id}`} onClose={onClose} width={620}>
      <form className="form" onSubmit={onSubmit} noValidate>
        <UserFields
          value={form}
          onChange={setForm}
          errors={errors}
          lockRoleAndStatus={isMe}
          lockRoleReason={
            user.role === "worker" ? "已有維護人員資料（服務範圍、分派紀錄），無法改為其他角色。" : null
          }
        />
        {errors._form && <ErrorNote message={errors._form} />}
        <div className="btn-row">
          <button className="btn primary" disabled={busy}>
            {busy ? "儲存中…" : "儲存變更"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ResetPasswordModal({ user, onClose }: { user: ManagedUser; onClose: () => void }) {
  const [password, setPassword] = useState(() => randomPassword());
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      await resetUserPassword(user.user_id, { new_password: password });
      setDone(true);
    } catch (err) {
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`重設 ${user.name} 的密碼`} onClose={onClose} width={520}>
      {done ? (
        <>
          <div className="note note-info small">
            新密碼：<code className="mono">{password}</code>
            <br />
            請以安全的方式交給 {user.name}，並提醒登入後到「個人資料」變更密碼。
          </div>
          <div className="btn-row" style={{ marginTop: 14 }}>
            <button className="btn primary" onClick={onClose}>
              完成
            </button>
          </div>
        </>
      ) : (
        <form className="form" onSubmit={onSubmit} noValidate>
          <FieldBox label="新密碼" required error={errors.new_password} hint={PASSWORD_HINT}>
            <div className="input-with-actions">
              <input value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
              <button type="button" className="btn small" onClick={() => setPassword(randomPassword())}>
                重新產生
              </button>
            </div>
          </FieldBox>
          {errors._form && <ErrorNote message={errors._form} />}
          <div className="btn-row">
            <button className="btn primary" disabled={busy || !password}>
              {busy ? "重設中…" : "重設密碼"}
            </button>
            <button type="button" className="btn" onClick={onClose}>
              取消
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}
