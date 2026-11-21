/** 顯示用的格式化工具。 */

const dateTimeFormat = new Intl.DateTimeFormat("zh-TW", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const dateFormat = new Intl.DateTimeFormat("zh-TW", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** ISO 時間 → 2026/11/21 15:04 */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "—" : dateTimeFormat.format(d);
}

/** ISO 日期 → 2026/11/21 */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return Number.isNaN(d.getTime()) ? "—" : dateFormat.format(d);
}

/** 相對時間：3 天前 / 2 小時前 */
export function fromNow(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  const diffMs = Date.now() - d.getTime();
  const minutes = Math.round(diffMs / 60000);
  if (minutes < 1) return "剛剛";
  if (minutes < 60) return `${minutes} 分鐘前`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} 小時前`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} 天前`;
  const months = Math.round(days / 30);
  if (months < 12) return `${months} 個月前`;
  return `${Math.round(months / 12)} 年前`;
}

/** 今天的日期字串，供日期輸入框當預設值與上限。 */
export function todayString(): string {
  return new Date().toISOString().slice(0, 10);
}

/** n 天後的日期字串，供「完成期限」快速選擇。 */
export function datePlus(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

/** 期限還剩幾天；負值表示已逾期。 */
export function daysUntil(due: string): number {
  const target = new Date(`${due}T00:00:00`).getTime();
  const base = new Date(todayString() + "T00:00:00").getTime();
  return Math.round((target - base) / 86400000);
}

/** 期限文字：逾期 3 天 / 今天到期 / 還有 5 天 */
export function dueText(due: string): string {
  const days = daysUntil(due);
  if (days < 0) return `逾期 ${-days} 天`;
  if (days === 0) return "今天到期";
  return `還有 ${days} 天`;
}

/** 座標顯示 */
export function formatCoord(lat: number, lng: number): string {
  return `${Number(lat).toFixed(5)}, ${Number(lng).toFixed(5)}`;
}

/** 帶正負號的積分 */
export function signed(n: number): string {
  return n > 0 ? `+${n}` : String(n);
}
