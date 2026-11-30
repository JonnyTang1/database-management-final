/**
 * Thin fetch wrapper for the Django REST API.
 *
 * The SPA and API share one origin (nginx in production, the Vite proxy in
 * development), so requests use relative `/api/...` paths and Django's
 * session cookie. Unsafe methods send the CSRF token from the `csrftoken`
 * cookie; call `ensureCsrf()` once before the first such request.
 */

export class ApiError extends Error {
  constructor(
    public status: number,
    public data: unknown,
  ) {
    super(`API request failed with status ${status}`);
  }
}

/**
 * 預設連接 Django 後端；設 `VITE_USE_MOCK=1` 時改由 src/api/mock 接手所有請求，
 * 可在沒有後端的情況下單獨展示前端（例如 `VITE_USE_MOCK=1 npm run dev`）。
 */
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === "1";

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

function getCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`))
    ?.split("=")[1];
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();

  if (USE_MOCK) {
    // 動態載入：未開啟 mock 建置時，mock 與種子資料會被切成獨立 chunk 而不會載入
    const { mockFetch } = await import("./mock/server");
    const res = await mockFetch(path, { ...init, method });
    if (res.status >= 400) throw new ApiError(res.status, res.data);
    return res.data as T;
  }

  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!SAFE_METHODS.has(method)) {
    const token = getCookie("csrftoken");
    if (token) headers.set("X-CSRFToken", decodeURIComponent(token));
  }

  const res = await fetch(`/api${path}`, {
    ...init,
    method,
    headers,
    credentials: "same-origin",
  });

  const isJson = res.headers.get("Content-Type")?.includes("application/json");
  const data = isJson ? await res.json() : await res.text();
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export const api = {
  get: <T>(path: string) => apiFetch<T>(path),
  post: <T>(path: string, body?: unknown) =>
    apiFetch<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(path: string, body?: unknown) =>
    apiFetch<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  patch: <T>(path: string, body?: unknown) =>
    apiFetch<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: <T>(path: string) => apiFetch<T>(path, { method: "DELETE" }),
};

export function ensureCsrf(): Promise<unknown> {
  return api.get("/csrf/");
}

export interface HealthResponse {
  status: "ok" | "error";
  database: boolean;
}

export const getHealth = () => api.get<HealthResponse>("/health/");

/**
 * 上傳一張照片（multipart），回傳後端儲存的路徑，再隨表單以 photo_urls 送出。
 * mock 模式沒有檔案儲存，改用 `uploads/<類別>/<時間戳>-<檔名>` 形式的假路徑。
 */
export async function uploadPhoto(file: File, category: string): Promise<string> {
  if (USE_MOCK) return `uploads/${category}/${Date.now()}-${file.name}`;
  const form = new FormData();
  form.append("file", file);
  form.append("category", category);
  const res = await apiFetch<{ photo_url: string }>("/uploads/", { method: "POST", body: form });
  return res.photo_url;
}

/** 將 API 錯誤轉成可顯示的訊息（DRF 的 detail 或欄位錯誤）。 */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    const data = err.data;
    if (data && typeof data === "object") {
      const d = data as Record<string, unknown>;
      if (typeof d.detail === "string") return d.detail;
      const parts = Object.entries(d).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join("、") : String(v)}`);
      if (parts.length) return parts.join("；");
    }
    return `HTTP ${err.status}`;
  }
  return err instanceof Error ? err.message : "未知錯誤";
}

/**
 * 取出 DRF 的欄位錯誤（{"email": ["..."]}），讓表單在對應欄位下方顯示；
 * `detail` 與 `non_field_errors` 放在 `_form`。
 */
export function fieldErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || !err.data || typeof err.data !== "object") {
    return { _form: errorMessage(err) };
  }
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(err.data as Record<string, unknown>)) {
    const text = Array.isArray(value) ? value.join("、") : String(value);
    out[key === "detail" || key === "non_field_errors" ? "_form" : key] = text;
  }
  return out;
}
