import type { ReactNode } from "react";

import {
  ACCOUNT_STATUS_LABEL,
  EMPLOYMENT_TYPE_LABEL,
  ROLE_LABEL,
  type AccountStatus,
  type EmploymentType,
  type ManagedUserInput,
  type Role,
  type Tone,
} from "../../api/types";

export const ROLE_TONE: Record<Role, Tone> = { general: "neutral", worker: "info", admin: "warn" };
export const STATUS_TONE: Record<AccountStatus, Tone> = { active: "ok", disabled: "error" };

export const ROLE_HINT: Record<Role, string> = {
  general: "可回報問題、申請認養與提出種樹許願。",
  worker: "接收管理員分派的案件與種植工作；建立後可在「維護人員範圍」指定服務範圍。",
  admin: "可使用所有管理功能與 Django 資料後台。",
};

/** 產生容易抄寫的隨機密碼（排除易混淆字元），供管理員建立帳號或重設密碼。 */
export function randomPassword(length = 12): string {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const bytes = new Uint32Array(length);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => chars[b % chars.length]).join("");
}

/** 建立與編輯共用的欄位：姓名、email、角色、人員類型、帳號狀態。 */
export function UserFields({
  value,
  onChange,
  errors,
  lockRoleAndStatus,
  lockRoleReason,
}: {
  value: ManagedUserInput;
  onChange: (value: ManagedUserInput) => void;
  errors: Record<string, string>;
  /** 編輯自己時不能改角色與狀態 */
  lockRoleAndStatus?: boolean;
  /** 已有維護人員資料時不能改成其他角色 */
  lockRoleReason?: string | null;
}) {
  const set = <K extends keyof ManagedUserInput>(key: K, v: ManagedUserInput[K]) => onChange({ ...value, [key]: v });

  return (
    <>
      <div className="field-row">
        <FieldBox label="姓名" required error={errors.name}>
          <input value={value.name} maxLength={50} onChange={(e) => set("name", e.target.value)} required />
        </FieldBox>
        <FieldBox label="電子郵件" required error={errors.email} hint="作為登入帳號，不可與其他使用者重複。">
          <input
            type="email"
            value={value.email}
            maxLength={100}
            onChange={(e) => set("email", e.target.value)}
            required
          />
        </FieldBox>
      </div>

      <FieldBox
        label="角色"
        required
        error={errors.role}
        hint={lockRoleAndStatus ? "不能變更自己的角色。" : (lockRoleReason ?? ROLE_HINT[value.role])}
      >
        <div className="segmented" role="radiogroup">
          {(Object.keys(ROLE_LABEL) as Role[]).map((role) => (
            <button
              key={role}
              type="button"
              role="radio"
              aria-checked={value.role === role}
              className={value.role === role ? "on" : ""}
              disabled={lockRoleAndStatus || (Boolean(lockRoleReason) && role !== value.role)}
              onClick={() =>
                onChange({
                  ...value,
                  role,
                  employment_type: role === "worker" ? (value.employment_type ?? "staff") : null,
                })
              }
            >
              {ROLE_LABEL[role]}
            </button>
          ))}
        </div>
      </FieldBox>

      {value.role === "worker" && (
        <FieldBox label="人員類型" required error={errors.employment_type}>
          <select
            value={value.employment_type ?? ""}
            onChange={(e) => set("employment_type", (e.target.value || null) as EmploymentType | null)}
          >
            {(Object.keys(EMPLOYMENT_TYPE_LABEL) as EmploymentType[]).map((t) => (
              <option key={t} value={t}>
                {EMPLOYMENT_TYPE_LABEL[t]}
              </option>
            ))}
          </select>
        </FieldBox>
      )}

      <FieldBox
        label="帳號狀態"
        error={errors.account_status}
        hint={lockRoleAndStatus ? "不能停用自己的帳號。" : "停用的帳號無法登入，但所有歷史紀錄都會保留。"}
      >
        <div className="segmented" role="radiogroup">
          {(Object.keys(ACCOUNT_STATUS_LABEL) as AccountStatus[]).map((s) => (
            <button
              key={s}
              type="button"
              role="radio"
              aria-checked={value.account_status === s}
              className={value.account_status === s ? "on" : ""}
              disabled={lockRoleAndStatus}
              onClick={() => set("account_status", s)}
            >
              {ACCOUNT_STATUS_LABEL[s]}
            </button>
          ))}
        </div>
      </FieldBox>
    </>
  );
}

/** 與 ui.tsx 的 Field 相同，另外可在欄位下方顯示錯誤訊息。 */
export function FieldBox({
  label,
  required,
  hint,
  error,
  children,
}: {
  label: string;
  required?: boolean;
  hint?: ReactNode;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="field">
      <span className="field-label">
        {label}
        {required && (
          <span className="req" aria-hidden="true">
            {" "}
            *
          </span>
        )}
      </span>
      {children}
      {error ? <span className="field-error">{error}</span> : hint && <span className="field-hint">{hint}</span>}
    </div>
  );
}
