/**
 * 前端用的 in-memory mock API。
 *
 * 後端業務 API 完成前，`VITE_USE_MOCK` 開啟時由這裡接手所有 `/api/...` 請求，
 * 讓前端可以獨立執行與展示。資料存在記憶體中，重新整理頁面即還原
 * （登入狀態存在 sessionStorage，重整後仍保持登入）。
 *
 * 這裡的邏輯同時示範了後端應有的行為（權限、狀態轉換、衍生欄位計算），
 * 實作後端時可直接對照。
 */

import type {
  AdopterSummary,
  Adoption,
  AdoptionApplicationReviewItem,
  AssignmentTask,
  CareLog,
  AccountStatus,
  Dashboard,
  EmploymentType,
  ManagedUser,
  MapTree,
  MapWish,
  MaintResult,
  MaintResultReviewItem,
  Page,
  Role,
  SpeciesTrait,
  Suspension,
  Ticket,
  Tree,
  TreeDetail,
  User,
  UserBrief,
  Violation,
  Wish,
  Worker,
  Zipcode,
  ZipcodeGeo,
} from "../types";
import * as seed from "./data";

// ---------------------------------------------------------------- 可變狀態

const db = {
  users: seed.users.map((r) => ({ ...r })),
  workers: seed.workers.map((r) => ({ ...r })),
  workerAreas: seed.workerAreas.map((r) => ({ ...r })),
  zipcodes: seed.zipcodes.map((r) => ({ ...r })),
  species: seed.species.map((r) => ({ ...r })),
  trees: seed.trees.map((r) => ({ ...r })),
  tickets: seed.tickets.map((r) => ({ ...r })),
  ticketPhotos: seed.ticketPhotos.map((r) => ({ ...r })),
  assignments: seed.assignments.map((r) => ({ ...r })),
  maintResults: seed.maintResults.map((r) => ({ ...r })),
  resultPhotos: seed.resultPhotos.map((r) => ({ ...r })),
  applications: seed.applications.map((r) => ({ ...r })),
  suspensions: seed.suspensions.map((r) => ({ ...r })),
  adoptions: seed.adoptions.map((r) => ({ ...r })),
  careLogs: seed.careLogs.map((r) => ({ ...r })),
  logPhotos: seed.logPhotos.map((r) => ({ ...r })),
  violations: seed.violations.map((r) => ({ ...r })),
  wishes: seed.wishes.map((r) => ({ ...r })),
};

const SESSION_KEY = "mock-session-user-id";

function readSession(): number | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    return raw ? Number(raw) : null;
  } catch {
    return null;
  }
}

function writeSession(userId: number | null) {
  try {
    if (userId === null) sessionStorage.removeItem(SESSION_KEY);
    else sessionStorage.setItem(SESSION_KEY, String(userId));
  } catch {
    /* sessionStorage 不可用時僅影響重整後的登入狀態 */
  }
}

let currentUserId: number | null = readSession();

/** 各資料表的流水號產生器。 */
const nextId = (() => {
  const counters: Record<string, number> = {
    ticket: Math.max(...db.tickets.map((t) => t.ticket_id)),
    assignment: Math.max(...db.assignments.map((a) => a.assignment_id)),
    result: Math.max(...db.maintResults.map((r) => r.result_id)),
    application: Math.max(...db.applications.map((a) => a.application_id)),
    suspension: Math.max(...db.suspensions.map((s) => s.suspension_id)),
    log: Math.max(...db.careLogs.map((l) => l.log_id)),
    violation: Math.max(...db.violations.map((v) => v.violation_id)),
    wish: Math.max(...db.wishes.map((w) => w.wish_id)),
  };
  return (key: keyof typeof counters) => ++counters[key];
})();

// ---------------------------------------------------------------- 工具

class HttpError extends Error {
  constructor(
    public status: number,
    public detail: string,
    /** 欄位錯誤（{"email": ["..."]}），與 DRF 的 400 回應格式相同；省略時回 {detail} */
    public data?: Record<string, string[]>,
  ) {
    super(detail);
  }
}

const bad = (detail: string) => new HttpError(400, detail);
const forbidden = (detail = "沒有執行這項操作的權限") => new HttpError(403, detail);
const notFound = (detail = "找不到資料") => new HttpError(404, detail);

const now = () => new Date().toISOString();
const today = () => new Date().toISOString().slice(0, 10);

function me() {
  if (currentUserId === null) throw new HttpError(401, "尚未登入");
  const user = db.users.find((u) => u.user_id === currentUserId);
  if (!user) throw new HttpError(401, "尚未登入");
  return user;
}

function requireAdmin() {
  const user = me();
  if (user.role !== "admin") throw forbidden("此功能僅限管理員使用");
  return user;
}

function requireWorker() {
  const user = me();
  if (user.role !== "worker") throw forbidden("此功能僅限維護人員使用");
  return user;
}

function userName(id: number | null): string | null {
  if (id === null) return null;
  return db.users.find((u) => u.user_id === id)?.name ?? null;
}

function boroughOf(zipcode: string): string {
  return db.zipcodes.find((z) => z.zipcode === zipcode)?.borough ?? "";
}

function paginate<T>(items: T[], pageNum: number, pageSize: number): Page<T> {
  const start = (pageNum - 1) * pageSize;
  return {
    count: items.length,
    next: start + pageSize < items.length ? `page=${pageNum + 1}` : null,
    previous: pageNum > 1 ? `page=${pageNum - 1}` : null,
    results: items.slice(start, start + pageSize),
  };
}

function toUser(row: seed.UserRow): User {
  return {
    user_id: row.user_id,
    name: row.name,
    email: row.email,
    role: row.role,
    account_status: row.account_status,
    last_login: row.last_login,
    is_staff: row.role === "admin",
  };
}

function toUserBrief(row: seed.UserRow): UserBrief {
  return { user_id: row.user_id, name: row.name, email: row.email, role: row.role };
}

// ---------------------------------------------------------------- 衍生資料

/** 目前仍在進行中的認養（released_at 為 NULL）。 */
function currentAdoptionOfTree(treeId: number) {
  return db.adoptions.find((a) => {
    if (a.released_at !== null) return false;
    const app = db.applications.find((x) => x.application_id === a.application_id);
    return app?.tree_id === treeId;
  });
}

function openTicketCount(treeId: number): number {
  return db.tickets.filter((t) => t.tree_id === treeId && isOpenTicket(t)).length;
}

/** 尚未結束的案件（未結案、未不受理、未取消）。 */
function isOpenTicket(t: seed.TicketRow): boolean {
  return t.status !== "rejected" && t.status !== "cancelled" && t.resolved_at === null;
}

/** 與後端 tickets.services.cancel_error 相同：回傳不可取消的原因，可取消則為 null。 */
function cancelError(t: seed.TicketRow, userId: number | null): string | null {
  if (t.status === "rejected") return "案件已不受理，無法取消。";
  if (t.status === "cancelled") return "案件已經取消了。";
  if (t.resolved_at !== null) return "案件已結案，無法取消。";
  const user = db.users.find((u) => u.user_id === userId);
  if (!user) return "請先登入。";
  if (user.role === "admin") return null;
  if (t.reporter_id !== null && t.reporter_id === user.user_id) return null;
  return "只有回報人或管理員可以取消這筆案件。";
}

function toTree(row: seed.TreeRow): Tree {
  const adoption = currentAdoptionOfTree(row.tree_id);
  const app = adoption ? db.applications.find((a) => a.application_id === adoption.application_id) : undefined;
  return {
    ...row,
    borough: boroughOf(row.zipcode),
    is_adopted: Boolean(adoption),
    adopter_name: app ? userName(app.user_id) : null,
    open_ticket_count: openTicketCount(row.tree_id),
  };
}

function toSpecies(row: seed.SpeciesRow): SpeciesTrait {
  return { ...row };
}

function toMaintResult(row: seed.MaintResultRow): MaintResult {
  return {
    ...row,
    reviewed_by_name: userName(row.reviewed_by),
    photos: db.resultPhotos.filter((p) => p.result_id === row.result_id).map((p) => p.photo_url),
  };
}

function assignmentsOfTicket(ticketId: number) {
  return db.assignments
    .filter((a) => a.ticket_id === ticketId)
    .sort((x, y) => y.assigned_at.localeCompare(x.assigned_at))
    .map((a) => ({
      ...a,
      assignee_name: userName(a.assignee_id) ?? "",
      assignee_role: db.users.find((u) => u.user_id === a.assignee_id)?.role ?? ("general" as const),
      assigned_by_name: userName(a.assigned_by) ?? "",
      results: db.maintResults
        .filter((r) => r.assignment_id === a.assignment_id)
        .sort((x, y) => y.submitted_at.localeCompare(x.submitted_at))
        .map(toMaintResult),
    }));
}

function toTicket(row: seed.TicketRow): Ticket {
  const tree = db.trees.find((t) => t.tree_id === row.tree_id);
  return {
    ...row,
    tree_address: tree?.address ?? "",
    tree_zipcode: tree?.zipcode ?? "",
    tree_borough: tree ? boroughOf(tree.zipcode) : "",
    tree_spc_common: tree?.spc_common ?? null,
    reporter_name: userName(row.reporter_id),
    accepted_by_name: userName(row.accepted_by),
    cancelled_by: row.cancelled_by ?? null,
    cancelled_by_name: userName(row.cancelled_by ?? null),
    cancelled_at: row.cancelled_at ?? null,
    cancel_reason: row.cancel_reason ?? null,
    can_cancel: cancelError(row, currentUserId) === null,
    photos: db.ticketPhotos.filter((p) => p.ticket_id === row.ticket_id).map((p) => p.photo_url),
    assignments: assignmentsOfTicket(row.ticket_id),
  };
}

function toAdoption(row: seed.AdoptionRow): Adoption {
  const app = db.applications.find((a) => a.application_id === row.application_id)!;
  const tree = db.trees.find((t) => t.tree_id === app.tree_id);
  const logs = db.careLogs.filter((l) => l.application_id === row.application_id);
  const approved = logs.filter((l) => l.status === "approved");
  const vios = db.violations.filter((v) => v.application_id === row.application_id);
  const earned = approved.reduce((sum, l) => sum + l.points_earned, 0);
  const deducted = vios.reduce((sum, v) => sum + v.points_deducted, 0);
  const lastLog = approved.map((l) => l.work_date).sort().at(-1) ?? null;
  return {
    application_id: row.application_id,
    user_id: app.user_id,
    user_name: userName(app.user_id) ?? "",
    tree_id: app.tree_id,
    tree_address: tree?.address ?? "",
    tree_zipcode: tree?.zipcode ?? "",
    tree_spc_common: tree?.spc_common ?? null,
    adopted_at: row.adopted_at,
    released_at: row.released_at,
    end_reason: row.end_reason,
    suspension_id: row.suspension_id,
    points_earned: earned,
    points_deducted: deducted,
    net_points: earned - deducted,
    log_count: logs.length,
    violation_count: vios.length,
    last_log_date: lastLog,
  };
}

function toCareLog(row: seed.CareLogRow): CareLog {
  const app = db.applications.find((a) => a.application_id === row.application_id)!;
  const tree = db.trees.find((t) => t.tree_id === app.tree_id);
  return {
    ...row,
    tree_id: app.tree_id,
    tree_address: tree?.address ?? "",
    user_id: app.user_id,
    user_name: userName(app.user_id) ?? "",
    reviewed_by_name: userName(row.reviewed_by),
    photos: db.logPhotos.filter((p) => p.log_id === row.log_id).map((p) => p.photo_url),
  };
}

function toViolation(row: seed.ViolationRow): Violation {
  const app = db.applications.find((a) => a.application_id === row.application_id)!;
  const tree = db.trees.find((t) => t.tree_id === app.tree_id);
  return {
    ...row,
    tree_id: app.tree_id,
    tree_address: tree?.address ?? "",
    user_id: app.user_id,
    user_name: userName(app.user_id) ?? "",
    recorded_by_name: userName(row.recorded_by) ?? "",
  };
}

/** 目前停權中（有尚未復權的停權紀錄）；與後端 has_active_suspension 相同。 */
function isSuspended(userId: number): boolean {
  return db.suspensions.some((s) => s.user_id === userId && !s.lifted_at);
}

function suspensionCount(userId: number): number {
  return db.suspensions.filter((s) => s.user_id === userId).length;
}

function toSuspension(row: seed.SuspensionRow): Suspension {
  return {
    ...row,
    user_name: userName(row.user_id) ?? "",
    suspended_by_name: userName(row.suspended_by) ?? "",
    is_active: !row.lifted_at,
    lifted_at: row.lifted_at ?? null,
    lifted_by: row.lifted_by ?? null,
    lifted_by_name: userName(row.lifted_by ?? null),
    lift_reason: row.lift_reason ?? null,
    terminated_applications: db.adoptions
      .filter((a) => a.suspension_id === row.suspension_id)
      .map((a) => a.application_id),
  };
}

function workerZipcodes(userId: number): string[] {
  return db.workerAreas.filter((a) => a.user_id === userId).map((a) => a.zipcode).sort();
}

function openAssignmentCount(userId: number): number {
  return db.assignments.filter((a) => {
    if (a.assignee_id !== userId) return false;
    const ticket = db.tickets.find((t) => t.ticket_id === a.ticket_id);
    if (!ticket || ticket.resolved_at !== null || ticket.status !== "accepted") return false;
    const latest = latestResult(a.assignment_id);
    return !latest || latest.status === "need_more";
  }).length;
}

function toWorker(row: seed.WorkerRow): Worker {
  const user = db.users.find((u) => u.user_id === row.user_id)!;
  return {
    user_id: row.user_id,
    name: user.name,
    email: user.email,
    employment_type: row.employment_type,
    area_source: row.area_source,
    area_set_by: row.area_set_by,
    area_set_by_name: userName(row.area_set_by),
    area_set_at: row.area_set_at,
    zipcodes: workerZipcodes(row.user_id),
    open_assignments: openAssignmentCount(row.user_id),
  };
}

function latestResult(assignmentId: number): seed.MaintResultRow | undefined {
  return db.maintResults
    .filter((r) => r.assignment_id === assignmentId)
    .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))[0];
}

function toAssignmentTask(row: seed.AssignmentRow): AssignmentTask {
  const ticket = db.tickets.find((t) => t.ticket_id === row.ticket_id)!;
  const tree = db.trees.find((t) => t.tree_id === ticket.tree_id);
  const latest = latestResult(row.assignment_id);
  return {
    assignment_id: row.assignment_id,
    ticket_id: row.ticket_id,
    assignee_id: row.assignee_id,
    assignee_name: userName(row.assignee_id) ?? "",
    assignee_role: db.users.find((u) => u.user_id === row.assignee_id)?.role ?? "general",
    assigned_by: row.assigned_by,
    assigned_by_name: userName(row.assigned_by) ?? "",
    assigned_at: row.assigned_at,
    due_date: row.due_date,
    results: db.maintResults
      .filter((r) => r.assignment_id === row.assignment_id)
      .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))
      .map(toMaintResult),
    issue_type: ticket.issue_type,
    description: ticket.description,
    ticket_type: ticket.ticket_type,
    tree_id: ticket.tree_id,
    tree_address: tree?.address ?? "",
    tree_zipcode: tree?.zipcode ?? "",
    ticket_photos: db.ticketPhotos.filter((p) => p.ticket_id === ticket.ticket_id).map((p) => p.photo_url),
    latest_status: latest?.status ?? null,
    resolved: ticket.resolved_at !== null,
    cancelled: ticket.status === "cancelled",
    cancel_reason: ticket.cancel_reason ?? null,
  };
}

function toApplicationItem(row: seed.ApplicationRow): AdoptionApplicationReviewItem {
  const tree = db.trees.find((t) => t.tree_id === row.tree_id);
  const userAdoptions = db.adoptions.filter((a) => {
    const app = db.applications.find((x) => x.application_id === a.application_id);
    return app?.user_id === row.user_id;
  });
  const summaries = userAdoptions.map(toAdoption);
  return {
    application_id: row.application_id,
    user_id: row.user_id,
    user_name: userName(row.user_id) ?? "",
    tree_id: row.tree_id,
    tree_address: tree?.address ?? "",
    tree_zipcode: tree?.zipcode ?? "",
    tree_spc_common: tree?.spc_common ?? null,
    applied_at: row.applied_at,
    status: row.status,
    reviewed_by: row.reviewed_by,
    reviewed_by_name: userName(row.reviewed_by),
    reviewed_at: row.reviewed_at,
    review_note: row.review_note,
    applicant_current_adoptions: userAdoptions.filter((a) => a.released_at === null).length,
    applicant_total_points: summaries.reduce((sum, a) => sum + a.net_points, 0),
    applicant_violation_count: summaries.reduce((sum, a) => sum + a.violation_count, 0),
    applicant_suspended: isSuspended(row.user_id),
    applicant_suspension_count: suspensionCount(row.user_id),
  };
}

/** 以最近的路樹推定許願地點的郵遞區號（實作後端時可改用 GIS 查詢）。 */
function zipcodeOfPoint(lat: number, lng: number): string | null {
  let best: { zipcode: string; dist: number } | null = null;
  for (const t of db.trees) {
    const d = (Number(t.latitude) - lat) ** 2 + (Number(t.longitude) - lng) ** 2;
    if (!best || d < best.dist) best = { zipcode: t.zipcode, dist: d };
  }
  return best?.zipcode ?? null;
}

function toWish(row: seed.WishRow): Wish {
  return {
    ...row,
    requester_name: userName(row.requester_id) ?? "",
    worker_name: userName(row.worker_id),
    reviewed_by_name: userName(row.reviewed_by),
    zipcode: zipcodeOfPoint(row.lat, row.lng),
  };
}

// ---------------------------------------------------------------- 路由

type Body = Record<string, unknown>;

interface Ctx {
  params: string[];
  query: URLSearchParams;
  body: Body;
}

type Handler = (ctx: Ctx) => unknown;

interface Route {
  method: string;
  pattern: RegExp;
  handler: Handler;
}

const routes: Route[] = [];

function route(method: string, pattern: string, handler: Handler) {
  // `:x` 代表一段路徑參數
  const source = "^" + pattern.replace(/:[a-z_]+/g, "([^/]+)") + "$";
  routes.push({ method, pattern: new RegExp(source), handler });
}

const num = (v: string) => Number(v);
const str = (b: Body, k: string): string => (typeof b[k] === "string" ? (b[k] as string) : "");
const int = (b: Body, k: string): number => Number(b[k]);
const bool = (b: Body, k: string): boolean => b[k] === true;
const strArr = (b: Body, k: string): string[] => (Array.isArray(b[k]) ? (b[k] as string[]) : []);
const flag = (q: URLSearchParams, k: string): boolean => q.get(k) === "true";

// ---- 基礎 -------------------------------------------------------

route("GET", "/health/", () => ({ status: "ok", database: true }));
route("GET", "/csrf/", () => ({ detail: "CSRF cookie set（mock 模式不需要）" }));

route("GET", "/auth/me/", () => {
  const user = db.users.find((u) => u.user_id === currentUserId);
  return { user: user ? toUser(user) : null };
});

route("POST", "/auth/login/", ({ body }) => {
  const email = str(body, "email").trim().toLowerCase();
  const password = str(body, "password");
  const user = db.users.find((u) => u.email.toLowerCase() === email);
  if (!user || user.password !== password) throw bad("電子郵件或密碼錯誤");
  if (user.account_status === "disabled") throw bad("此帳號已停用");
  user.last_login = now();
  currentUserId = user.user_id;
  writeSession(user.user_id);
  return { user: toUser(user) };
});

route("POST", "/auth/logout/", () => {
  currentUserId = null;
  writeSession(null);
  return { user: null };
});

// ---- 帳號（註冊、個人資料、使用者管理） ------------------------

/** 簡化版的密碼規則（後端另有常見密碼與相似度檢查）。 */
function checkMockPassword(field: string, password: string) {
  if (password.length < 8) throw fieldError(field, "密碼長度太短。密碼必須包含至少 8 個字元。");
  if (/^\d+$/.test(password)) throw fieldError(field, "這個密碼只包含數字。");
}

function fieldError(field: string, message: string) {
  return new HttpError(400, message, { [field]: [message] });
}

function uniqueEmail(email: string, excludeId?: number) {
  const value = email.trim().toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value)) throw fieldError("email", "請輸入有效的電子郵件地址。");
  if (db.users.some((u) => u.email.toLowerCase() === value && u.user_id !== excludeId)) {
    throw fieldError("email", "這個電子郵件已經註冊過。");
  }
  return value;
}

function toManagedUser(row: seed.UserRow): ManagedUser {
  const worker = row.role === "worker" ? db.workers.find((w) => w.user_id === row.user_id) : undefined;
  return {
    user_id: row.user_id,
    name: row.name,
    email: row.email,
    role: row.role,
    account_status: row.account_status,
    last_login: row.last_login,
    employment_type: worker?.employment_type ?? null,
  };
}

route("POST", "/auth/register/", ({ body }) => {
  if (currentUserId !== null) throw bad("您已經登入，請先登出再註冊新帳號。");
  const name = str(body, "name").trim();
  if (!name) throw fieldError("name", "請輸入姓名。");
  const email = uniqueEmail(str(body, "email"));
  const password = str(body, "password");
  checkMockPassword("password", password);
  const row: seed.UserRow = {
    user_id: Math.max(...db.users.map((u) => u.user_id)) + 1,
    name,
    email,
    password,
    last_login: now(),
    role: "general",
    account_status: "active",
  };
  db.users.push(row);
  currentUserId = row.user_id;
  writeSession(row.user_id);
  return { user: toUser(row) };
});

route("GET", "/accounts/me/", () => ({ user: toUser(me()) }));

route("PATCH", "/accounts/me/", ({ body }) => {
  const row = me();
  const extra = Object.keys(body).filter((k) => k !== "name" && k !== "email");
  if (extra.length) throw fieldError(extra[0], "不允許的欄位。");
  if ("name" in body) {
    const name = str(body, "name").trim();
    if (!name) throw fieldError("name", "請輸入姓名。");
    row.name = name;
  }
  if ("email" in body) row.email = uniqueEmail(str(body, "email"), row.user_id);
  return { user: toUser(row) };
});

route("POST", "/accounts/me/password/", ({ body }) => {
  const row = me();
  if (str(body, "current_password") !== row.password) throw fieldError("current_password", "目前的密碼不正確。");
  const password = str(body, "new_password");
  if (password === row.password) throw fieldError("new_password", "新密碼不可與目前的密碼相同。");
  checkMockPassword("new_password", password);
  row.password = password;
  return { detail: "密碼已更新。" };
});

route("GET", "/accounts/users/", ({ query }) => {
  requireAdmin();
  const search = (query.get("search") ?? "").trim().toLowerCase();
  const role = query.get("role") ?? "";
  const status = query.get("account_status") ?? "";
  const rows = db.users
    .filter((u) => !role || u.role === role)
    .filter((u) => !status || u.account_status === status)
    .filter((u) => !search || `${u.user_id} ${u.name} ${u.email}`.toLowerCase().includes(search))
    .sort((a, b) => a.user_id - b.user_id)
    .map(toManagedUser);
  return paginate(rows, Number(query.get("page") ?? 1), Number(query.get("page_size") ?? 20));
});

route("POST", "/accounts/users/", ({ body }) => {
  requireAdmin();
  const name = str(body, "name").trim();
  if (!name) throw fieldError("name", "請輸入姓名。");
  const email = uniqueEmail(str(body, "email"));
  const role = str(body, "role") as Role;
  if (!["general", "worker", "admin"].includes(role)) throw fieldError("role", "請選擇角色。");
  const employment = (body.employment_type ?? null) as EmploymentType | null;
  if (role === "worker" && !employment) throw fieldError("employment_type", "維護人員須選擇聘用類型。");
  const password = str(body, "password");
  if (!password) throw fieldError("password", "請設定初始密碼。");
  checkMockPassword("password", password);
  const row: seed.UserRow = {
    user_id: Math.max(...db.users.map((u) => u.user_id)) + 1,
    name,
    email,
    password,
    last_login: null,
    role,
    account_status: (str(body, "account_status") || "active") as AccountStatus,
  };
  db.users.push(row);
  if (role === "worker") {
    db.workers.push({
      user_id: row.user_id,
      employment_type: employment!,
      area_source: "self",
      area_set_by: null,
      area_set_at: null,
    });
  }
  return toManagedUser(row);
});

route("GET", "/accounts/users/:id/", ({ params }) => {
  requireAdmin();
  const row = db.users.find((u) => u.user_id === num(params[0]));
  if (!row) throw notFound("找不到這位使用者。");
  return toManagedUser(row);
});

route("PATCH", "/accounts/users/:id/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.users.find((u) => u.user_id === num(params[0]));
  if (!row) throw notFound("找不到這位使用者。");
  if ("password" in body) throw fieldError("password", "請使用重設密碼功能。");
  const role = ("role" in body ? str(body, "role") : row.role) as Role;
  const status = ("account_status" in body ? str(body, "account_status") : row.account_status) as AccountStatus;
  if (row.user_id === admin.user_id && (role !== "admin" || status !== "active")) {
    throw bad("不能變更自己的角色或停用自己的帳號。");
  }
  const worker = db.workers.find((w) => w.user_id === row.user_id);
  if (worker && role !== "worker") throw bad("此使用者已有維護人員資料（服務範圍、分派紀錄），無法改為其他角色。");
  const employment = (body.employment_type ?? null) as EmploymentType | null;
  if (role === "worker" && !worker && !employment) throw fieldError("employment_type", "維護人員須選擇聘用類型。");
  if ("name" in body) {
    const name = str(body, "name").trim();
    if (!name) throw fieldError("name", "請輸入姓名。");
    row.name = name;
  }
  if ("email" in body) row.email = uniqueEmail(str(body, "email"), row.user_id);
  row.role = role;
  row.account_status = status;
  if (role === "worker") {
    if (!worker) {
      db.workers.push({ user_id: row.user_id, employment_type: employment!, area_source: "self", area_set_by: null, area_set_at: null });
    } else if (employment) {
      worker.employment_type = employment;
    }
  }
  return toManagedUser(row);
});

route("POST", "/accounts/users/:id/password/", ({ params, body }) => {
  requireAdmin();
  const row = db.users.find((u) => u.user_id === num(params[0]));
  if (!row) throw notFound("找不到這位使用者。");
  const password = str(body, "new_password");
  checkMockPassword("new_password", password);
  row.password = password;
  return { detail: `已重設 ${row.name} 的密碼。` };
});

// ---- 儀表板 -----------------------------------------------------

route("GET", "/dashboard/", () => {
  const user = me();
  const result: Dashboard = { general: null, worker: null, admin: null };

  const myAdoptionRows = db.adoptions.filter((a) => {
    const app = db.applications.find((x) => x.application_id === a.application_id);
    return app?.user_id === user.user_id;
  });
  const myAdoptions = myAdoptionRows.map(toAdoption);
  const myTickets = db.tickets.filter((t) => t.reporter_id === user.user_id);
  const myTasks = db.assignments.filter((a) => {
    if (a.assignee_id !== user.user_id) return false;
    const ticket = db.tickets.find((t) => t.ticket_id === a.ticket_id);
    if (!ticket || ticket.resolved_at !== null || ticket.status !== "accepted") return false;
    const latest = latestResult(a.assignment_id);
    return !latest || latest.status === "need_more";
  });

  result.general = {
    my_tickets: myTickets.length,
    my_open_tickets: myTickets.filter(isOpenTicket).length,
    my_adoptions: myAdoptionRows.filter((a) => a.released_at === null).length,
    my_pending_logs: db.careLogs.filter(
      (l) => l.status === "submitted" && myAdoptionRows.some((a) => a.application_id === l.application_id),
    ).length,
    my_tasks: myTasks.length,
    my_wishes: db.wishes.filter((w) => w.requester_id === user.user_id).length,
    net_points: myAdoptions.reduce((sum, a) => sum + a.net_points, 0),
  };

  if (user.role === "worker") {
    const tasks = db.assignments.filter((a) => a.assignee_id === user.user_id);
    const open = tasks.filter((a) => {
      const ticket = db.tickets.find((t) => t.ticket_id === a.ticket_id);
      if (!ticket || ticket.resolved_at !== null) return false;
      const latest = latestResult(a.assignment_id);
      return !latest || latest.status === "need_more";
    });
    const workerRow = db.workers.find((w) => w.user_id === user.user_id);
    result.worker = {
      open_tasks: open.length,
      overdue_tasks: open.filter((a) => a.due_date < today()).length,
      need_more_results: tasks.filter((a) => latestResult(a.assignment_id)?.status === "need_more").length,
      planting_tasks: db.wishes.filter((w) => w.worker_id === user.user_id && w.status === "approved").length,
      area_count: workerZipcodes(user.user_id).length,
      area_source: workerRow?.area_source ?? "self",
    };
  }

  if (user.role === "admin") {
    const unassigned = db.tickets.filter(
      (t) => t.status === "accepted" && t.resolved_at === null && !db.assignments.some((a) => a.ticket_id === t.ticket_id),
    );
    const overdue = db.assignments.filter((a) => {
      const ticket = db.tickets.find((t) => t.ticket_id === a.ticket_id);
      if (!ticket || ticket.resolved_at !== null) return false;
      const latest = latestResult(a.assignment_id);
      return (!latest || latest.status === "need_more") && a.due_date < today();
    });
    result.admin = {
      pending_tickets: db.tickets.filter((t) => t.status === "submitted").length,
      unassigned_tickets: unassigned.length,
      pending_results: db.maintResults.filter((r) => r.status === "pending").length,
      pending_applications: db.applications.filter((a) => a.status === "submitted").length,
      pending_logs: db.careLogs.filter((l) => l.status === "submitted").length,
      pending_wishes: db.wishes.filter((w) => w.status === "submitted").length,
      overdue_assignments: overdue.length,
      active_adoptions: db.adoptions.filter((a) => a.released_at === null).length,
      active_trees: db.trees.filter((t) => t.is_active).length,
    };
  }

  return result;
});

// ---- 主檔 -------------------------------------------------------

route("GET", "/trees/zipcodes/", ({ query }) => {
  const list: Zipcode[] = db.zipcodes.map((z) => ({
    ...z,
    tree_count: db.trees.filter((t) => t.zipcode === z.zipcode && t.is_active).length,
  }));
  if (!flag(query, "geo")) return list;
  // 與後端相同：以使用中路樹座標的平均值當作該區中心
  return list.map((z): ZipcodeGeo => {
    const trees = db.trees.filter((t) => t.zipcode === z.zipcode && t.is_active);
    if (!trees.length) return { ...z, center_lat: null, center_lng: null };
    const avg = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
    return { ...z, center_lat: avg(trees.map((t) => t.latitude)), center_lng: avg(trees.map((t) => t.longitude)) };
  });
});

route("GET", "/trees/species/", () => db.species.map(toSpecies));

// ---- 路樹 -------------------------------------------------------

/** 路樹列表與地圖共用的篩選條件（對應後端 trees.views.filter_trees）。 */
function filterTrees(query: URLSearchParams) {
  const search = (query.get("search") ?? "").trim().toLowerCase();
  const zipcode = query.get("zipcode") ?? "";
  const borough = query.get("borough") ?? "";
  const spc = query.get("spc_common") ?? "";
  const status = query.get("status") ?? "";
  const health = query.get("health") ?? "";
  const adoptable = flag(query, "adoptable");
  const isActive = query.get("is_active");
  const bbox = (query.get("bbox") ?? "").split(",").map(Number);
  const hasBbox = bbox.length === 4 && bbox.every(Number.isFinite);

  return db.trees.filter((t) => {
    if (isActive === "false") {
      if (t.is_active) return false;
    } else if (isActive === "all") {
      /* 不過濾 */
    } else if (!t.is_active) {
      return false;
    }
    if (zipcode && t.zipcode !== zipcode) return false;
    if (borough && boroughOf(t.zipcode) !== borough) return false;
    if (spc && t.spc_common !== spc) return false;
    if (status && t.status !== status) return false;
    if (health && t.health !== health) return false;
    if (query.get("adoption_open") === "true" && !t.adoption_open) return false;
    if (adoptable) {
      if (!t.adoption_open || t.status !== "Alive" || currentAdoptionOfTree(t.tree_id)) return false;
    }
    if (search) {
      const hay = `${t.tree_id} ${t.address} ${t.spc_common ?? ""} ${t.zipcode}`.toLowerCase();
      if (!hay.includes(search)) return false;
    }
    if (hasBbox) {
      const [south, west, north, east] = bbox;
      if (t.latitude < south || t.latitude > north || t.longitude < west || t.longitude > east) return false;
    }
    return true;
  });
}

route("GET", "/trees/", ({ query }) => {
  const rows = filterTrees(query).sort((a, b) => a.tree_id - b.tree_id);
  const pageNum = Number(query.get("page") ?? 1);
  const pageSize = Number(query.get("page_size") ?? 20);
  return paginate(rows.map(toTree), pageNum, pageSize);
});

route("GET", "/trees/map/", ({ query }) => {
  const limit = Math.min(Math.max(Number(query.get("limit") ?? 1000) || 1000, 1), 3000);
  const rows = filterTrees(query).sort((a, b) => a.tree_id - b.tree_id);
  const results: MapTree[] = rows.slice(0, limit).map((r) => {
    const t = toTree(r);
    return {
      tree_id: t.tree_id,
      latitude: t.latitude,
      longitude: t.longitude,
      spc_common: t.spc_common,
      address: t.address,
      zipcode: t.zipcode,
      status: t.status,
      health: t.health,
      adoption_open: t.adoption_open,
      is_active: t.is_active,
      is_adopted: t.is_adopted,
      open_ticket_count: t.open_ticket_count,
    };
  });
  return { count: results.length, truncated: rows.length > limit, results };
});

route("GET", "/trees/:id/", ({ params }) => {
  const row = db.trees.find((t) => t.tree_id === num(params[0]));
  if (!row) throw notFound("找不到這棵路樹");
  const detail: TreeDetail = {
    ...toTree(row),
    species: row.spc_common ? (db.species.find((s) => s.spc_common === row.spc_common) ?? null) : null,
    tickets: db.tickets
      .filter((t) => t.tree_id === row.tree_id)
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .map(toTicket),
    adoptions: db.adoptions
      .filter((a) => db.applications.find((x) => x.application_id === a.application_id)?.tree_id === row.tree_id)
      .map(toAdoption)
      .sort((a, b) => b.adopted_at.localeCompare(a.adopted_at)),
  };
  return detail;
});

route("POST", "/trees/", ({ body }) => {
  requireAdmin();
  const treeId = int(body, "tree_id");
  if (!treeId) throw bad("請輸入路樹編號");
  if (db.trees.some((t) => t.tree_id === treeId)) throw bad(`路樹編號 ${treeId} 已存在`);
  const row: seed.TreeRow = {
    tree_id: treeId,
    spc_common: str(body, "spc_common") || null,
    zipcode: str(body, "zipcode"),
    address: str(body, "address"),
    latitude: int(body, "latitude"),
    longitude: int(body, "longitude"),
    status: (str(body, "status") || "Alive") as seed.TreeRow["status"],
    health: (str(body, "health") || null) as seed.TreeRow["health"],
    root_stone: bool(body, "root_stone"),
    trunk_wire: bool(body, "trunk_wire"),
    brch_light: bool(body, "brch_light"),
    brch_shoe: bool(body, "brch_shoe"),
    adoption_open: body.adoption_open !== false,
    is_active: true,
    removed_at: null,
  };
  if (!row.zipcode) throw bad("請選擇郵遞區號");
  if (!row.address) throw bad("請輸入地址");
  db.trees.push(row);
  return toTree(row);
});

route("PATCH", "/trees/:id/", ({ params, body }) => {
  requireAdmin();
  const row = db.trees.find((t) => t.tree_id === num(params[0]));
  if (!row) throw notFound("找不到這棵路樹");
  for (const key of [
    "spc_common", "zipcode", "address", "latitude", "longitude",
    "status", "health", "root_stone", "trunk_wire", "brch_light", "brch_shoe", "adoption_open",
  ] as const) {
    if (key in body) (row as Record<string, unknown>)[key] = body[key] === "" ? null : body[key];
  }
  return toTree(row);
});

route("DELETE", "/trees/:id/", ({ params }) => {
  requireAdmin();
  const row = db.trees.find((t) => t.tree_id === num(params[0]));
  if (!row) throw notFound("找不到這棵路樹");
  // 軟刪除：保留資料列與所有關聯紀錄
  row.is_active = false;
  row.removed_at = now();
  row.adoption_open = false;
  // 進行中的認養一併結束
  const adoption = currentAdoptionOfTree(row.tree_id);
  if (adoption) {
    adoption.released_at = now();
    adoption.end_reason = "tree_removed";
  }
  // 審核中的申請一併駁回
  for (const app of db.applications) {
    if (app.tree_id === row.tree_id && app.status === "submitted") {
      app.status = "rejected";
      app.reviewed_at = now();
      app.review_note = "路樹已移除，系統自動駁回。";
    }
  }
  return { detail: `路樹 #${row.tree_id} 已標示為停用` };
});

route("POST", "/trees/:id/restore/", ({ params }) => {
  requireAdmin();
  const row = db.trees.find((t) => t.tree_id === num(params[0]));
  if (!row) throw notFound("找不到這棵路樹");
  row.is_active = true;
  row.removed_at = null;
  return toTree(row);
});

// ---- 問題案件 ---------------------------------------------------

route("GET", "/tickets/", ({ query }) => {
  const user = me();
  const mine = flag(query, "mine");
  const status = query.get("status") ?? "";
  const ticketType = query.get("ticket_type") ?? "";
  const stage = query.get("stage") ?? "";
  const treeId = query.get("tree_id");
  const search = (query.get("search") ?? "").trim().toLowerCase();

  if (!mine && user.role !== "admin") throw forbidden("只能查詢自己具名提出的案件");

  let rows = db.tickets.filter((t) => {
    if (mine && t.reporter_id !== user.user_id) return false;
    if (status && t.status !== status) return false;
    if (ticketType && t.ticket_type !== ticketType) return false;
    if (treeId && t.tree_id !== Number(treeId)) return false;
    const assigned = db.assignments.some((a) => a.ticket_id === t.ticket_id);
    if (stage === "pending" && t.status !== "submitted") return false;
    if (stage === "unassigned" && !(t.status === "accepted" && !assigned && t.resolved_at === null)) return false;
    if (stage === "in_progress" && !(t.status === "accepted" && assigned && t.resolved_at === null)) return false;
    if (stage === "resolved" && t.resolved_at === null) return false;
    if (stage === "cancelled" && t.status !== "cancelled") return false;
    if (search) {
      const tree = db.trees.find((x) => x.tree_id === t.tree_id);
      const hay = `${t.ticket_id} ${t.issue_type} ${t.description ?? ""} ${tree?.address ?? ""}`.toLowerCase();
      if (!hay.includes(search)) return false;
    }
    return true;
  });

  rows = rows.sort((a, b) => b.created_at.localeCompare(a.created_at));
  return paginate(rows.map(toTicket), Number(query.get("page") ?? 1), Number(query.get("page_size") ?? 20));
});

route("GET", "/tickets/assignments/mine/", ({ query }) => {
  const user = me();
  const done = flag(query, "done");
  const rows = db.assignments
    .filter((a) => a.assignee_id === user.user_id)
    .map(toAssignmentTask)
    .filter((t) => {
      const finished = t.resolved || t.cancelled || t.latest_status === "approved";
      return done ? finished : !finished;
    })
    .sort((a, b) => a.due_date.localeCompare(b.due_date));
  return rows;
});

route("POST", "/tickets/assignments/:id/results/", ({ params, body }) => {
  const user = me();
  const assignment = db.assignments.find((a) => a.assignment_id === num(params[0]));
  if (!assignment) throw notFound("找不到這筆分派");
  if (assignment.assignee_id !== user.user_id) throw forbidden("只能回報分派給自己的案件");
  const workDate = str(body, "work_date");
  const content = str(body, "content").trim();
  if (!workDate) throw bad("請填寫維護日期");
  if (!content) throw bad("請填寫處理內容");
  const resultId = nextId("result");
  db.maintResults.push({
    result_id: resultId,
    assignment_id: assignment.assignment_id,
    work_date: workDate,
    content,
    note: str(body, "note").trim() || null,
    submitted_at: now(),
    reviewed_at: null,
    status: "pending",
    reviewed_by: null,
    review_comment: null,
  });
  for (const url of strArr(body, "photo_urls")) db.resultPhotos.push({ result_id: resultId, photo_url: url });
  return toAssignmentTask(assignment);
});

route("GET", "/tickets/results/", ({ query }) => {
  requireAdmin();
  const status = query.get("status") ?? "";
  const rows = db.maintResults
    .filter((r) => !status || r.status === status)
    // 已取消案件的待檢查結果不需要再檢查
    .filter((r) => {
      if (status !== "pending") return true;
      const a = db.assignments.find((x) => x.assignment_id === r.assignment_id);
      return db.tickets.find((t) => t.ticket_id === a?.ticket_id)?.status !== "cancelled";
    })
    .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))
    .map((r): MaintResultReviewItem => {
      const assignment = db.assignments.find((a) => a.assignment_id === r.assignment_id)!;
      const ticket = db.tickets.find((t) => t.ticket_id === assignment.ticket_id)!;
      const tree = db.trees.find((t) => t.tree_id === ticket.tree_id);
      return {
        ...toMaintResult(r),
        ticket_id: ticket.ticket_id,
        issue_type: ticket.issue_type,
        tree_id: ticket.tree_id,
        tree_address: tree?.address ?? "",
        assignee_name: userName(assignment.assignee_id) ?? "",
        due_date: assignment.due_date,
      };
    });
  return paginate(rows, Number(query.get("page") ?? 1), Number(query.get("page_size") ?? 20));
});

route("POST", "/tickets/results/:id/review/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.maintResults.find((r) => r.result_id === num(params[0]));
  if (!row) throw notFound("找不到這筆維護結果");
  const ofAssignment = db.assignments.find((a) => a.assignment_id === row.assignment_id);
  if (db.tickets.find((t) => t.ticket_id === ofAssignment?.ticket_id)?.status === "cancelled") {
    throw bad("案件已取消，不需要再檢查維護結果。");
  }
  const status = str(body, "status");
  if (status !== "approved" && status !== "need_more") throw bad("審核結果只能是通過或需補件");
  row.status = status;
  row.reviewed_by = admin.user_id;
  row.reviewed_at = now();
  row.review_comment = str(body, "review_comment").trim() || null;
  if (status === "need_more" && !row.review_comment) throw bad("要求補件時請填寫補件說明");
  const assignment = db.assignments.find((a) => a.assignment_id === row.assignment_id)!;
  const ticket = db.tickets.find((t) => t.ticket_id === assignment.ticket_id)!;
  const tree = db.trees.find((t) => t.tree_id === ticket.tree_id);
  return {
    ...toMaintResult(row),
    ticket_id: ticket.ticket_id,
    issue_type: ticket.issue_type,
    tree_id: ticket.tree_id,
    tree_address: tree?.address ?? "",
    assignee_name: userName(assignment.assignee_id) ?? "",
    due_date: assignment.due_date,
  };
});

route("GET", "/tickets/:id/assignable/", ({ params }) => {
  requireAdmin();
  const ticket = db.tickets.find((t) => t.ticket_id === num(params[0]));
  if (!ticket) throw notFound("找不到這筆案件");
  const tree = db.trees.find((t) => t.tree_id === ticket.tree_id);
  const adoption = tree ? currentAdoptionOfTree(tree.tree_id) : undefined;
  const app = adoption ? db.applications.find((a) => a.application_id === adoption.application_id) : undefined;
  const adopterRow = app ? db.users.find((u) => u.user_id === app.user_id) : undefined;
  const workers = db.workers
    .filter((w) => (tree ? workerZipcodes(w.user_id).includes(tree.zipcode) : true))
    .map(toWorker);
  const result: { adopter: UserBrief | null; workers: Worker[] } = {
    adopter: adopterRow ? toUserBrief(adopterRow) : null,
    workers,
  };
  return result;
});

route("GET", "/tickets/:id/", ({ params }) => {
  const user = me();
  const row = db.tickets.find((t) => t.ticket_id === num(params[0]));
  if (!row) throw notFound("找不到這筆案件");
  if (user.role !== "admin" && row.reporter_id !== user.user_id) {
    const isAssignee = db.assignments.some((a) => a.ticket_id === row.ticket_id && a.assignee_id === user.user_id);
    if (!isAssignee) throw forbidden("只能查詢自己具名提出或分派給自己的案件");
  }
  return toTicket(row);
});

route("POST", "/tickets/", ({ body }) => {
  // 未登入也能回報，一律為匿名
  const user = currentUserId === null ? null : me();
  const treeId = int(body, "tree_id");
  const tree = db.trees.find((t) => t.tree_id === treeId);
  if (!tree || !tree.is_active) throw bad("請選擇一棵有效的路樹");
  const issueType = str(body, "issue_type").trim();
  if (!issueType) throw bad("請選擇問題類型");
  const row: seed.TicketRow = {
    ticket_id: nextId("ticket"),
    tree_id: treeId,
    ticket_type: "report",
    issue_type: issueType,
    description: str(body, "description").trim() || null,
    reporter_id: !user || bool(body, "anonymous") ? null : user.user_id,
    created_at: now(),
    accepted_by: null,
    accepted_at: null,
    status: "submitted",
    resolved_at: null,
  };
  db.tickets.push(row);
  for (const url of strArr(body, "photo_urls")) db.ticketPhotos.push({ ticket_id: row.ticket_id, photo_url: url });
  return toTicket(row);
});

route("POST", "/tickets/scheduled/", ({ body }) => {
  const admin = requireAdmin();
  const treeId = int(body, "tree_id");
  const tree = db.trees.find((t) => t.tree_id === treeId);
  if (!tree || !tree.is_active) throw bad("請選擇一棵有效的路樹");
  if (currentAdoptionOfTree(treeId)) throw bad("這棵樹已有認養人，定期維護案件僅適用於無認養人的路樹");
  const row: seed.TicketRow = {
    ticket_id: nextId("ticket"),
    tree_id: treeId,
    ticket_type: "scheduled",
    issue_type: str(body, "issue_type").trim() || "定期修剪",
    description: str(body, "description").trim() || null,
    reporter_id: null, // 定期維護沒有回報人
    created_at: now(),
    accepted_by: admin.user_id,
    accepted_at: now(),
    status: "accepted", // 由管理員建立，直接進入已受理
    resolved_at: null,
  };
  db.tickets.push(row);
  return toTicket(row);
});

route("POST", "/tickets/:id/review/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.tickets.find((t) => t.ticket_id === num(params[0]));
  if (!row) throw notFound("找不到這筆案件");
  if (row.status !== "submitted") throw bad("這筆案件已經審核過了");
  const action = str(body, "action");
  if (action !== "accept" && action !== "reject") throw bad("請選擇受理或不受理");
  row.status = action === "accept" ? "accepted" : "rejected";
  row.accepted_by = admin.user_id;
  row.accepted_at = now();
  return toTicket(row);
});

route("POST", "/tickets/:id/assign/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.tickets.find((t) => t.ticket_id === num(params[0]));
  if (!row) throw notFound("找不到這筆案件");
  if (row.status !== "accepted") throw bad("只有已受理的案件可以分派");
  if (row.resolved_at !== null) throw bad("案件已結案");
  const assigneeId = int(body, "assignee_id");
  const assignee = db.users.find((u) => u.user_id === assigneeId);
  if (!assignee) throw bad("請選擇處理人員");
  // 與後端相同：維護人員的服務範圍須涵蓋該樹，否則須為該樹目前的認養人
  const tree = db.trees.find((t) => t.tree_id === row.tree_id)!;
  if (assignee.role === "worker") {
    if (!workerZipcodes(assigneeId).includes(tree.zipcode))
      throw bad(`該維護人員的服務範圍不包含郵遞區號 ${tree.zipcode}。`);
  } else {
    const adoption = currentAdoptionOfTree(tree.tree_id);
    const app = adoption ? db.applications.find((a) => a.application_id === adoption.application_id) : undefined;
    if (app?.user_id !== assigneeId) throw bad("處理人員須為服務範圍涵蓋該路樹的維護人員，或該路樹目前的認養人。");
  }
  const dueDate = str(body, "due_date");
  if (!dueDate) throw bad("請指定完成期限");
  if (dueDate < today()) throw bad("完成期限不可早於今天。");
  db.assignments.push({
    assignment_id: nextId("assignment"),
    ticket_id: row.ticket_id,
    assignee_id: assigneeId,
    assigned_by: admin.user_id,
    assigned_at: now(),
    due_date: dueDate,
  });
  return toTicket(row);
});

route("POST", "/tickets/:id/cancel/", ({ params, body }) => {
  const user = me();
  const row = db.tickets.find((t) => t.ticket_id === num(params[0]));
  if (!row) throw notFound("找不到這筆案件");
  const reason = str(body, "reason").trim();
  if (!reason) throw new HttpError(400, "請說明取消原因。", { reason: ["請說明取消原因。"] });
  const error = cancelError(row, user.user_id);
  if (error) throw user.role === "admin" || row.reporter_id === user.user_id ? bad(error) : forbidden(error);
  row.status = "cancelled";
  row.cancelled_by = user.user_id;
  row.cancelled_at = now();
  row.cancel_reason = reason;
  return toTicket(row);
});

route("POST", "/tickets/:id/resolve/", ({ params }) => {
  requireAdmin();
  const row = db.tickets.find((t) => t.ticket_id === num(params[0]));
  if (!row) throw notFound("找不到這筆案件");
  if (row.resolved_at !== null) throw bad("案件已結案。");
  // 與後端相同：最新一次分派的最新維護結果須已通過
  const latest = db.assignments
    .filter((a) => a.ticket_id === row.ticket_id)
    .sort((a, b) => b.assignment_id - a.assignment_id)[0];
  if (!latest || latestResult(latest.assignment_id)?.status !== "approved") throw bad("尚無通過檢查的維護結果，無法結案。");
  row.resolved_at = now();
  return toTicket(row);
});

// ---- 認養申請 ---------------------------------------------------

route("GET", "/adoptions/applications/", ({ query }) => {
  const user = me();
  const mine = flag(query, "mine");
  if (!mine && user.role !== "admin") throw forbidden("只能查詢自己的認養申請");
  const status = query.get("status") ?? "";
  const rows = db.applications
    .filter((a) => (!mine || a.user_id === user.user_id) && (!status || a.status === status))
    .sort((a, b) => b.applied_at.localeCompare(a.applied_at))
    .map(toApplicationItem);
  return paginate(rows, Number(query.get("page") ?? 1), Number(query.get("page_size") ?? 20));
});

route("POST", "/adoptions/applications/", ({ body }) => {
  const user = me();
  if (user.role !== "general") throw forbidden("只有一般使用者可以申請認養");
  if (isSuspended(user.user_id)) throw bad("帳號目前停權中，無法提出新的認養申請；如需恢復資格請與管理員聯繫。");
  const treeId = int(body, "tree_id");
  const tree = db.trees.find((t) => t.tree_id === treeId);
  if (!tree || !tree.is_active) throw bad("請選擇一棵有效的路樹");
  if (!tree.adoption_open) throw bad("這棵樹目前未開放認養");
  if (currentAdoptionOfTree(treeId)) throw bad("這棵樹已經有認養人了");
  if (db.applications.some((a) => a.tree_id === treeId && a.user_id === user.user_id && a.status === "submitted"))
    throw bad("你已經對這棵樹提出申請，請等待審核");
  const row: seed.ApplicationRow = {
    application_id: nextId("application"),
    user_id: user.user_id,
    tree_id: treeId,
    applied_at: now(),
    status: "submitted",
    reviewed_by: null,
    reviewed_at: null,
    review_note: null,
  };
  db.applications.push(row);
  return toApplicationItem(row);
});

route("POST", "/adoptions/applications/:id/review/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.applications.find((a) => a.application_id === num(params[0]));
  if (!row) throw notFound("找不到這筆申請");
  if (row.status !== "submitted") throw bad("這筆申請已經審核過了");
  const status = str(body, "status");
  if (status !== "approved" && status !== "rejected") throw bad("審核結果只能是核准或駁回");
  if (status === "approved" && currentAdoptionOfTree(row.tree_id)) throw bad("這棵樹已經有認養人了");
  if (status === "approved" && isSuspended(row.user_id)) throw bad("申請人目前停權中，無法核准；如需核准請先為其復權。");
  row.status = status;
  row.reviewed_by = admin.user_id;
  row.reviewed_at = now();
  row.review_note = str(body, "review_note").trim() || null;
  if (status === "approved") {
    db.adoptions.push({
      application_id: row.application_id,
      adopted_at: now(),
      released_at: null,
      end_reason: null,
      suspension_id: null,
    });
  }
  return toApplicationItem(row);
});

// ---- 認養關係 ---------------------------------------------------

route("GET", "/adoptions/mine/", () => {
  const user = me();
  return db.adoptions
    .filter((a) => db.applications.find((x) => x.application_id === a.application_id)?.user_id === user.user_id)
    .map(toAdoption)
    .sort((a, b) => Number(Boolean(a.released_at)) - Number(Boolean(b.released_at)) || b.adopted_at.localeCompare(a.adopted_at));
});

route("GET", "/adoptions/", ({ query }) => {
  requireAdmin();
  const userId = query.get("user_id");
  const current = flag(query, "current");
  return db.adoptions
    .filter((a) => {
      if (current && a.released_at !== null) return false;
      if (userId) {
        const app = db.applications.find((x) => x.application_id === a.application_id);
        if (app?.user_id !== Number(userId)) return false;
      }
      return true;
    })
    .map(toAdoption);
});

route("POST", "/adoptions/:id/release/", ({ params }) => {
  const user = me();
  const row = db.adoptions.find((a) => a.application_id === num(params[0]));
  if (!row) throw notFound("找不到這筆認養");
  const app = db.applications.find((a) => a.application_id === row.application_id)!;
  if (app.user_id !== user.user_id && user.role !== "admin") throw forbidden("只能結束自己的認養");
  if (row.released_at !== null) throw bad("這筆認養已經結束了");
  row.released_at = now();
  row.end_reason = "voluntary";
  return toAdoption(row);
});

// ---- 維護日誌 ---------------------------------------------------

route("GET", "/adoptions/care-logs/", ({ query }) => {
  const user = me();
  const mine = flag(query, "mine");
  if (!mine && user.role !== "admin") throw forbidden("只能查詢自己的維護日誌");
  const status = query.get("status") ?? "";
  const applicationId = query.get("application_id");
  const rows = db.careLogs
    .filter((l) => {
      const app = db.applications.find((a) => a.application_id === l.application_id);
      if (mine && app?.user_id !== user.user_id) return false;
      if (status && l.status !== status) return false;
      if (applicationId && l.application_id !== Number(applicationId)) return false;
      return true;
    })
    .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))
    .map(toCareLog);
  return paginate(rows, Number(query.get("page") ?? 1), Number(query.get("page_size") ?? 20));
});

route("POST", "/adoptions/care-logs/", ({ body }) => {
  const user = me();
  const applicationId = int(body, "application_id");
  const adoption = db.adoptions.find((a) => a.application_id === applicationId);
  if (!adoption) throw bad("找不到這筆認養");
  const app = db.applications.find((a) => a.application_id === applicationId)!;
  if (app.user_id !== user.user_id) throw forbidden("只能為自己的認養提交日誌");
  if (adoption.released_at !== null) throw bad("這筆認養已經結束，無法再提交日誌");
  const workDate = str(body, "work_date");
  const content = str(body, "content").trim();
  if (!workDate) throw bad("請填寫維護日期");
  if (workDate > today()) throw bad("維護日期不能是未來日期");
  if (!content) throw bad("請填寫工作內容");
  const logId = nextId("log");
  const row: seed.CareLogRow = {
    log_id: logId,
    application_id: applicationId,
    work_date: workDate,
    content,
    note: str(body, "note").trim() || null,
    submitted_at: now(),
    status: "submitted",
    reviewed_by: null,
    reviewed_at: null,
    points_earned: 0,
  };
  db.careLogs.push(row);
  for (const url of strArr(body, "photo_urls")) db.logPhotos.push({ log_id: logId, photo_url: url });
  return toCareLog(row);
});

route("POST", "/adoptions/care-logs/:id/review/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.careLogs.find((l) => l.log_id === num(params[0]));
  if (!row) throw notFound("找不到這筆日誌");
  if (row.status !== "submitted") throw bad("這筆日誌已經審核過了");
  const status = str(body, "status");
  if (status !== "approved" && status !== "rejected") throw bad("審核結果只能是通過或駁回");
  const points = Number(body.points_earned ?? 0);
  if (!Number.isInteger(points) || points < 0) throw bad("積分必須是 0 以上的整數");
  // 企畫書 2.4.2：status = rejected 時 points_earned 必須為 0
  row.status = status;
  row.points_earned = status === "approved" ? points : 0;
  row.reviewed_by = admin.user_id;
  row.reviewed_at = now();
  return toCareLog(row);
});

// ---- 違規與停權 -------------------------------------------------

route("GET", "/adoptions/violations/", ({ query }) => {
  const user = me();
  const mine = flag(query, "mine");
  if (!mine && user.role !== "admin") throw forbidden("只能查詢自己的違規紀錄");
  const userId = query.get("user_id");
  return db.violations
    .filter((v) => {
      const app = db.applications.find((a) => a.application_id === v.application_id);
      if (mine && app?.user_id !== user.user_id) return false;
      if (userId && app?.user_id !== Number(userId)) return false;
      return true;
    })
    .sort((a, b) => b.recorded_at.localeCompare(a.recorded_at))
    .map(toViolation);
});

route("POST", "/adoptions/violations/", ({ body }) => {
  const admin = requireAdmin();
  const applicationId = int(body, "application_id");
  if (!db.adoptions.some((a) => a.application_id === applicationId)) throw bad("找不到這筆認養");
  const points = Number(body.points_deducted ?? 0);
  if (!Number.isInteger(points) || points <= 0) throw bad("扣除積分必須大於 0");
  const reason = str(body, "reason").trim();
  if (!reason) throw bad("請填寫違規原因");
  const ticketId = body.ticket_id === null || body.ticket_id === undefined || body.ticket_id === "" ? null : Number(body.ticket_id);
  if (ticketId !== null && !db.tickets.some((t) => t.ticket_id === ticketId)) throw bad("找不到這筆案件");
  const row: seed.ViolationRow = {
    violation_id: nextId("violation"),
    application_id: applicationId,
    ticket_id: ticketId,
    reason,
    points_deducted: points,
    recorded_by: admin.user_id,
    recorded_at: now(),
  };
  db.violations.push(row);
  return toViolation(row);
});

route("GET", "/adoptions/adopters/", () => {
  requireAdmin();
  const byUser = new Map<number, AdopterSummary>();
  for (const adoptionRow of db.adoptions) {
    const a = toAdoption(adoptionRow);
    const user = db.users.find((u) => u.user_id === a.user_id)!;
    const entry = byUser.get(a.user_id) ?? {
      user_id: a.user_id,
      user_name: a.user_name,
      email: user.email,
      current_adoptions: 0,
      total_points: 0,
      violation_count: 0,
      points_deducted: 0,
      last_violation_at: null,
      suspended: isSuspended(a.user_id),
      suspension_count: suspensionCount(a.user_id),
    };
    entry.current_adoptions += a.released_at === null ? 1 : 0;
    entry.total_points += a.net_points;
    entry.violation_count += a.violation_count;
    entry.points_deducted += a.points_deducted;
    const last = db.violations
      .filter((v) => v.application_id === a.application_id)
      .map((v) => v.recorded_at)
      .sort()
      .at(-1);
    if (last && (!entry.last_violation_at || last > entry.last_violation_at)) entry.last_violation_at = last;
    byUser.set(a.user_id, entry);
  }
  return [...byUser.values()].sort((a, b) => b.violation_count - a.violation_count || a.total_points - b.total_points);
});

route("GET", "/adoptions/suspensions/", () => {
  requireAdmin();
  return [...db.suspensions].sort((a, b) => b.suspended_at.localeCompare(a.suspended_at)).map(toSuspension);
});

route("GET", "/adoptions/suspensions/mine/", () => {
  const user = me();
  return db.suspensions
    .filter((s) => s.user_id === user.user_id)
    .sort((a, b) => b.suspended_at.localeCompare(a.suspended_at))
    .map(toSuspension);
});

route("POST", "/adoptions/suspensions/:id/lift/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.suspensions.find((s) => s.suspension_id === num(params[0]));
  if (!row) throw notFound("找不到這筆停權紀錄。");
  const reason = str(body, "reason").trim();
  if (!reason) throw new HttpError(400, "請說明復權原因。", { reason: ["請說明復權原因。"] });
  if (row.lifted_at) throw bad("這筆停權已經復權了。");
  row.lifted_at = now();
  row.lifted_by = admin.user_id;
  row.lift_reason = reason;
  return toSuspension(row);
});

route("POST", "/adoptions/suspensions/", ({ body }) => {
  const admin = requireAdmin();
  const userId = int(body, "user_id");
  if (!db.users.some((u) => u.user_id === userId)) throw bad("找不到這位使用者");
  const reason = str(body, "reason").trim();
  if (!reason) throw bad("請填寫停權原因");
  const current = db.adoptions.filter(
    (a) => a.released_at === null && db.applications.find((x) => x.application_id === a.application_id)?.user_id === userId,
  );
  const requested = Array.isArray(body.application_ids) ? (body.application_ids as number[]).map(Number) : [];
  const targets = requested.length ? current.filter((a) => requested.includes(a.application_id)) : current;
  if (!targets.length) throw bad("這位使用者目前沒有可終止的認養");
  const row: seed.SuspensionRow = {
    suspension_id: nextId("suspension"),
    user_id: userId,
    reason,
    suspended_by: admin.user_id,
    suspended_at: now(),
  };
  db.suspensions.push(row);
  for (const adoption of targets) {
    adoption.released_at = now();
    adoption.end_reason = "suspended";
    adoption.suspension_id = row.suspension_id;
    // 停權後對應路樹重新開放申請
    const app = db.applications.find((a) => a.application_id === adoption.application_id)!;
    const tree = db.trees.find((t) => t.tree_id === app.tree_id);
    if (tree && tree.is_active) tree.adoption_open = true;
  }
  return toSuspension(row);
});

// ---- 種樹許願 ---------------------------------------------------

route("GET", "/wishes/map/", ({ query }) => {
  const user = me();
  const bbox = (query.get("bbox") ?? "").split(",").map(Number);
  const hasBbox = bbox.length === 4 && bbox.every(Number.isFinite);
  return db.wishes
    .filter((w) => w.status === "submitted" || w.status === "approved")
    .filter((w) => !hasBbox || (w.lat >= bbox[0] && w.lat <= bbox[2] && w.lng >= bbox[1] && w.lng <= bbox[3]))
    .map(
      (w): MapWish => ({
        wish_id: w.wish_id,
        wished_species: w.wished_species,
        lat: w.lat,
        lng: w.lng,
        status: w.status,
        mine: w.requester_id === user.user_id,
      }),
    );
});

route("GET", "/wishes/", ({ query }) => {
  const user = me();
  const mine = flag(query, "mine");
  const assignedToMe = flag(query, "assigned_to_me");
  if (!mine && !assignedToMe && user.role !== "admin") throw forbidden("只能查詢自己提出的許願");
  const status = query.get("status") ?? "";
  const rows = db.wishes
    .filter((w) => {
      if (mine && w.requester_id !== user.user_id) return false;
      if (assignedToMe && w.worker_id !== user.user_id) return false;
      if (status && w.status !== status) return false;
      return true;
    })
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .map(toWish);
  return paginate(rows, Number(query.get("page") ?? 1), Number(query.get("page_size") ?? 20));
});

route("POST", "/wishes/", ({ body }) => {
  const user = me();
  const species = str(body, "wished_species");
  if (!db.species.some((s) => s.spc_common === species)) throw bad("請選擇希望種植的樹種");
  const address = str(body, "address").trim();
  if (!address) throw bad("請填寫希望種植的地址");
  const lat = Number(body.lat);
  const lng = Number(body.lng);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) throw bad("請填寫有效的座標");
  const row: seed.WishRow = {
    wish_id: nextId("wish"),
    requester_id: user.user_id,
    wished_species: species,
    worker_id: null,
    new_tree_id: null,
    address,
    lat,
    lng,
    reviewed_by: null,
    reviewed_at: null,
    status: "submitted",
    created_at: now(),
  };
  db.wishes.push(row);
  return toWish(row);
});

route("POST", "/wishes/:id/review/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.wishes.find((w) => w.wish_id === num(params[0]));
  if (!row) throw notFound("找不到這筆許願");
  if (row.status !== "submitted") throw bad("這筆許願已經審核過了");
  const status = str(body, "status");
  if (status !== "approved" && status !== "rejected") throw bad("審核結果只能是核准或駁回");
  row.status = status;
  row.reviewed_by = admin.user_id;
  row.reviewed_at = now();
  return toWish(row);
});

route("POST", "/wishes/:id/assign/", ({ params, body }) => {
  requireAdmin();
  const row = db.wishes.find((w) => w.wish_id === num(params[0]));
  if (!row) throw notFound("找不到這筆許願");
  if (row.status !== "approved") throw bad("只有已核准的許願可以指定種植人員");
  const workerId = int(body, "worker_id");
  if (!db.workers.some((w) => w.user_id === workerId)) throw bad("請選擇維護人員");
  row.worker_id = workerId;
  return toWish(row);
});

route("POST", "/wishes/:id/plant/", ({ params, body }) => {
  const user = requireWorker();
  const row = db.wishes.find((w) => w.wish_id === num(params[0]));
  if (!row) throw notFound("找不到這筆許願");
  if (row.worker_id !== user.user_id) throw forbidden("只能回報分派給自己的種植工作");
  if (row.status !== "approved") throw bad("這筆許願目前不在待種植狀態");
  const treeId = int(body, "tree_id");
  if (!treeId) throw bad("請輸入新路樹的編號");
  if (db.trees.some((t) => t.tree_id === treeId)) throw bad(`路樹編號 ${treeId} 已存在`);
  const zipcode = str(body, "zipcode");
  if (!db.zipcodes.some((z) => z.zipcode === zipcode)) throw bad("請選擇郵遞區號");
  db.trees.push({
    tree_id: treeId,
    spc_common: row.wished_species,
    zipcode,
    address: str(body, "address").trim() || row.address,
    latitude: Number(body.latitude ?? row.lat),
    longitude: Number(body.longitude ?? row.lng),
    status: "Alive",
    health: "Good",
    root_stone: false,
    trunk_wire: false,
    brch_light: false,
    brch_shoe: false,
    adoption_open: true,
    is_active: true,
    removed_at: null,
  });
  row.new_tree_id = treeId;
  row.status = "planted";
  return toWish(row);
});

// ---- 維護人員 / 服務範圍 ----------------------------------------

route("GET", "/accounts/workers/", ({ query }) => {
  requireAdmin();
  const zipcode = query.get("zipcode") ?? "";
  return db.workers
    .map(toWorker)
    .filter((w) => !zipcode || w.zipcodes.includes(zipcode))
    .sort((a, b) => a.name.localeCompare(b.name));
});

route("GET", "/accounts/me/area/", () => {
  const user = requireWorker();
  const row = db.workers.find((w) => w.user_id === user.user_id);
  if (!row) throw notFound("找不到維護人員資料");
  return toWorker(row);
});

route("PUT", "/accounts/me/area/", ({ body }) => {
  const user = requireWorker();
  const row = db.workers.find((w) => w.user_id === user.user_id);
  if (!row) throw notFound("找不到維護人員資料");
  if (row.area_source === "admin") throw forbidden("服務範圍已由管理員指定，無法自行修改");
  const zipcodes = strArr(body, "zipcodes");
  if (!zipcodes.length) throw bad("請至少選擇一個郵遞區號");
  if (zipcodes.some((z) => !db.zipcodes.some((x) => x.zipcode === z))) throw bad("包含無效的郵遞區號");
  db.workerAreas = db.workerAreas.filter((a) => a.user_id !== user.user_id);
  for (const zipcode of zipcodes) db.workerAreas.push({ user_id: user.user_id, zipcode });
  row.area_set_at = now();
  return toWorker(row);
});

route("PUT", "/accounts/workers/:id/area/", ({ params, body }) => {
  const admin = requireAdmin();
  const row = db.workers.find((w) => w.user_id === num(params[0]));
  if (!row) throw notFound("找不到維護人員資料");
  const zipcodes = strArr(body, "zipcodes");
  if (!zipcodes.length) throw bad("請至少選擇一個郵遞區號");
  if (zipcodes.some((z) => !db.zipcodes.some((x) => x.zipcode === z))) throw bad("包含無效的郵遞區號");
  db.workerAreas = db.workerAreas.filter((a) => a.user_id !== row.user_id);
  for (const zipcode of zipcodes) db.workerAreas.push({ user_id: row.user_id, zipcode });
  // 管理員指定後鎖定該人員自行修改的權限
  row.area_source = "admin";
  row.area_set_by = admin.user_id;
  row.area_set_at = now();
  return toWorker(row);
});

route("POST", "/accounts/workers/:id/area/unlock/", ({ params }) => {
  requireAdmin();
  const row = db.workers.find((w) => w.user_id === num(params[0]));
  if (!row) throw notFound("找不到維護人員資料");
  row.area_source = "self";
  row.area_set_by = null;
  return toWorker(row);
});

// ---------------------------------------------------------------- 入口

export interface MockResponse {
  status: number;
  data: unknown;
}

/** 模擬網路延遲，讓載入狀態在 demo 時看得出來。 */
const delay = () => new Promise((resolve) => setTimeout(resolve, 120 + Math.random() * 180));

export async function mockFetch(path: string, init: RequestInit): Promise<MockResponse> {
  await delay();
  const method = (init.method ?? "GET").toUpperCase();
  const [pathname, search = ""] = path.split("?");
  const query = new URLSearchParams(search);
  let body: Body = {};
  if (typeof init.body === "string") {
    try {
      body = JSON.parse(init.body) as Body;
    } catch {
      body = {};
    }
  }

  for (const r of routes) {
    if (r.method !== method) continue;
    const match = r.pattern.exec(pathname);
    if (!match) continue;
    try {
      return { status: 200, data: r.handler({ params: match.slice(1), query, body }) };
    } catch (err) {
      if (err instanceof HttpError) return { status: err.status, data: err.data ?? { detail: err.detail } };
      throw err;
    }
  }
  return { status: 404, data: { detail: `mock API 沒有這個端點：${method} ${pathname}` } };
}
