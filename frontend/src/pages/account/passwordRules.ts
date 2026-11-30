/** 與後端 AUTH_PASSWORD_VALIDATORS 一致的提示文字（實際檢查以後端為準）。 */
export const PASSWORD_HINT = "至少 8 個字元，不可全為數字、過於常見，或與姓名、電子郵件太相似。";

/** 前端先做的基本檢查，減少來回；回傳錯誤訊息或 null。 */
export function checkPassword(password: string, confirm: string): string | null {
  if (password.length < 8) return "密碼至少需要 8 個字元。";
  if (/^\d+$/.test(password)) return "密碼不可全為數字。";
  if (password !== confirm) return "兩次輸入的密碼不一致。";
  return null;
}
