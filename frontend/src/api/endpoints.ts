/**
 * 所有業務 API 的 typed wrapper。
 *
 * 這個檔案同時是前後端的介面契約：後端只要實作這裡列出的路徑與
 * 請求 / 回應格式（詳見 docs/frontend-api.md），前端不需要任何改動。
 */

import { api } from "./client";
import type {
  AccountStatus,
  AdopterSummary,
  Adoption,
  AdoptionApplication,
  AdoptionApplicationReviewItem,
  ApplicationStatus,
  AssignmentTask,
  CareLog,
  CareLogInput,
  CareLogStatus,
  Dashboard,
  MaintResultInput,
  ManagedUser,
  ManagedUserInput,
  MapTreeResponse,
  MapWish,
  MaintResultReviewItem,
  MaintResultStatus,
  Page,
  PlantInput,
  Role,
  ScheduledTicketInput,
  SpeciesTrait,
  Suspension,
  SuspensionInput,
  Ticket,
  TicketInput,
  TicketStatus,
  TicketType,
  Tree,
  TreeDetail,
  TreeInput,
  User,
  UserBrief,
  Violation,
  ViolationInput,
  Wish,
  WishInput,
  WishStatus,
  Worker,
  Zipcode,
  ZipcodeGeo,
} from "./types";

/** 把查詢條件組成 query string，略過空值。 */
function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const str = search.toString();
  return str ? `?${str}` : "";
}

// ---------------------------------------------------------------- 帳號

/** 個人資料（姓名、email）；角色與帳號狀態只有管理員能改。 */
export const updateMyProfile = (body: { name?: string; email?: string }) =>
  api.patch<{ user: User }>("/accounts/me/", body);
export const changeMyPassword = (body: { current_password: string; new_password: string }) =>
  api.post<{ detail: string }>("/accounts/me/password/", body);

export interface UserQuery {
  search?: string;
  role?: Role | "";
  account_status?: AccountStatus | "";
  page?: number;
  page_size?: number;
}

export const listUsers = (query: UserQuery = {}) => api.get<Page<ManagedUser>>(`/accounts/users/${qs({ ...query })}`);
export const getUser = (userId: number) => api.get<ManagedUser>(`/accounts/users/${userId}/`);
export const createUser = (body: ManagedUserInput) => api.post<ManagedUser>("/accounts/users/", body);
export const updateUser = (userId: number, body: Partial<ManagedUserInput>) =>
  api.patch<ManagedUser>(`/accounts/users/${userId}/`, body);
export const resetUserPassword = (userId: number, body: { new_password: string }) =>
  api.post<{ detail: string }>(`/accounts/users/${userId}/password/`, body);

// ---------------------------------------------------------------- 儀表板

export const getDashboard = () => api.get<Dashboard>("/dashboard/");

// ---------------------------------------------------------------- 主檔（下拉選單用）

export const listZipcodes = () => api.get<Zipcode[]>("/trees/zipcodes/");
/** 附上由路樹座標推估的中心，供地圖選取維護範圍。 */
export const listZipcodesGeo = () => api.get<ZipcodeGeo[]>("/trees/zipcodes/?geo=true");
export const listSpecies = () => api.get<SpeciesTrait[]>("/trees/species/");

// ---------------------------------------------------------------- 路樹

export interface TreeQuery {
  search?: string;
  zipcode?: string;
  borough?: string;
  spc_common?: string;
  status?: string;
  health?: string;
  adoption_open?: boolean;
  /** 只列出目前可申請認養的樹（開放認養、尚無認養人、存活） */
  adoptable?: boolean;
  /** 預設只回傳使用中的路樹；管理員可帶 false 看已軟刪除的，或 "all" 看全部 */
  is_active?: boolean | "all";
  page?: number;
  page_size?: number;
}

/** 地圖檢索：bbox=south,west,north,east 範圍內的路樹（不分頁，最多 limit 棵）。 */
export const listTreesInBounds = (query: Omit<TreeQuery, "page" | "page_size"> & { bbox?: string; limit?: number }) =>
  api.get<MapTreeResponse>(`/trees/map/${qs({ ...query })}`);
export const listTrees = (query: TreeQuery = {}) => api.get<Page<Tree>>(`/trees/${qs({ ...query })}`);
export const getTree = (treeId: number) => api.get<TreeDetail>(`/trees/${treeId}/`);
export const createTree = (body: TreeInput) => api.post<Tree>("/trees/", body);
export const updateTree = (treeId: number, body: Partial<TreeInput>) => api.patch<Tree>(`/trees/${treeId}/`, body);
/** 軟刪除：後端將 is_active 設為 FALSE 並記錄 removed_at，不實際刪除資料列。 */
export const removeTree = (treeId: number) => api.delete<{ detail: string }>(`/trees/${treeId}/`);
export const restoreTree = (treeId: number) => api.post<Tree>(`/trees/${treeId}/restore/`);

// ---------------------------------------------------------------- 問題案件

export interface TicketQuery {
  /** 只看自己具名回報的案件 */
  mine?: boolean;
  status?: TicketStatus | "";
  ticket_type?: TicketType | "";
  /** 管理員篩選：未分派 / 處理中 / 已完成 */
  stage?: "pending" | "unassigned" | "in_progress" | "resolved" | "cancelled" | "";
  tree_id?: number;
  search?: string;
  page?: number;
  page_size?: number;
}

export const listTickets = (query: TicketQuery = {}) => api.get<Page<Ticket>>(`/tickets/${qs({ ...query })}`);
export const getTicket = (ticketId: number) => api.get<Ticket>(`/tickets/${ticketId}/`);
export const createTicket = (body: TicketInput) => api.post<Ticket>("/tickets/", body);
/** 管理員建立定期維護案件（ticket_type = scheduled、reporter_id 為 NULL）。 */
export const createScheduledTicket = (body: ScheduledTicketInput) => api.post<Ticket>("/tickets/scheduled/", body);
/** 管理員受理或不受理案件。 */
export const reviewTicket = (ticketId: number, body: { action: "accept" | "reject" }) =>
  api.post<Ticket>(`/tickets/${ticketId}/review/`, body);
/** 管理員分派處理人員與完成期限。 */
export const assignTicket = (ticketId: number, body: { assignee_id: number; due_date: string }) =>
  api.post<Ticket>(`/tickets/${ticketId}/assign/`, body);
/** 管理員確認案件完成。 */
export const resolveTicket = (ticketId: number) => api.post<Ticket>(`/tickets/${ticketId}/resolve/`);
/** 取消案件（回報人或管理員，結案前任何階段）；需說明原因，保留取消紀錄。 */
export const cancelTicket = (ticketId: number, body: { reason: string }) =>
  api.post<Ticket>(`/tickets/${ticketId}/cancel/`, body);

/** 分派案件時可選的處理人員：認養人優先，其餘依維護範圍過濾。 */
export const listAssignableUsers = (ticketId: number) =>
  api.get<{ adopter: UserBrief | null; workers: Worker[] }>(`/tickets/${ticketId}/assignable/`);

// ---------------------------------------------------------------- 分派與維護結果

/** 處理人員（維護人員或認養人）的待辦案件。 */
export const listMyTasks = (query: { done?: boolean } = {}) =>
  api.get<AssignmentTask[]>(`/tickets/assignments/mine/${qs({ ...query })}`);

export const submitMaintResult = (assignmentId: number, body: MaintResultInput) =>
  api.post<AssignmentTask>(`/tickets/assignments/${assignmentId}/results/`, body);

export interface MaintResultQuery {
  status?: MaintResultStatus | "";
  page?: number;
  page_size?: number;
}

export const listMaintResults = (query: MaintResultQuery = {}) =>
  api.get<Page<MaintResultReviewItem>>(`/tickets/results/${qs({ ...query })}`);

export const reviewMaintResult = (
  resultId: number,
  body: { status: "approved" | "need_more"; review_comment: string },
) => api.post<MaintResultReviewItem>(`/tickets/results/${resultId}/review/`, body);

// ---------------------------------------------------------------- 認養申請

export interface ApplicationQuery {
  mine?: boolean;
  status?: ApplicationStatus | "";
  page?: number;
  page_size?: number;
}

export const listApplications = (query: ApplicationQuery = {}) =>
  api.get<Page<AdoptionApplicationReviewItem>>(`/adoptions/applications/${qs({ ...query })}`);

export const applyAdoption = (body: { tree_id: number }) =>
  api.post<AdoptionApplication>("/adoptions/applications/", body);

export const reviewApplication = (
  applicationId: number,
  body: { status: "approved" | "rejected"; review_note: string },
) => api.post<AdoptionApplication>(`/adoptions/applications/${applicationId}/review/`, body);

// ---------------------------------------------------------------- 認養關係

export const listMyAdoptions = () => api.get<Adoption[]>("/adoptions/mine/");
export const listAdoptions = (query: { user_id?: number; current?: boolean } = {}) =>
  api.get<Adoption[]>(`/adoptions/${qs({ ...query })}`);
/** 認養人自願結束認養。 */
export const releaseAdoption = (applicationId: number) =>
  api.post<Adoption>(`/adoptions/${applicationId}/release/`);

// ---------------------------------------------------------------- 維護日誌

export interface CareLogQuery {
  mine?: boolean;
  status?: CareLogStatus | "";
  application_id?: number;
  page?: number;
  page_size?: number;
}

export const listCareLogs = (query: CareLogQuery = {}) =>
  api.get<Page<CareLog>>(`/adoptions/care-logs/${qs({ ...query })}`);

export const submitCareLog = (body: CareLogInput) => api.post<CareLog>("/adoptions/care-logs/", body);

export const reviewCareLog = (
  logId: number,
  body: { status: "approved" | "rejected"; points_earned: number },
) => api.post<CareLog>(`/adoptions/care-logs/${logId}/review/`, body);

// ---------------------------------------------------------------- 違規與停權

export const listViolations = (query: { mine?: boolean; user_id?: number } = {}) =>
  api.get<Violation[]>(`/adoptions/violations/${qs({ ...query })}`);

export const createViolation = (body: ViolationInput) => api.post<Violation>("/adoptions/violations/", body);

export const listAdopters = () => api.get<AdopterSummary[]>("/adoptions/adopters/");
export const listSuspensions = () => api.get<Suspension[]>("/adoptions/suspensions/");
/** 自己的停權紀錄（含已復權），最新在前。 */
export const listMySuspensions = () => api.get<Suspension[]>("/adoptions/suspensions/mine/");
/** 復權：恢復申請認養的資格；停權紀錄與已終止的認養保留。 */
export const liftSuspension = (suspensionId: number, body: { reason: string }) =>
  api.post<Suspension>(`/adoptions/suspensions/${suspensionId}/lift/`, body);
export const createSuspension = (body: SuspensionInput) => api.post<Suspension>("/adoptions/suspensions/", body);

// ---------------------------------------------------------------- 種樹許願

export interface WishQuery {
  mine?: boolean;
  status?: WishStatus | "";
  /** 維護人員只看分派給自己的種植工作 */
  assigned_to_me?: boolean;
  page?: number;
  page_size?: number;
}

export const listWishes = (query: WishQuery = {}) => api.get<Page<Wish>>(`/wishes/${qs({ ...query })}`);
export const listWishesInBounds = (bbox: string) => api.get<MapWish[]>(`/wishes/map/${qs({ bbox })}`);
export const createWish = (body: WishInput) => api.post<Wish>("/wishes/", body);
export const reviewWish = (wishId: number, body: { status: "approved" | "rejected" }) =>
  api.post<Wish>(`/wishes/${wishId}/review/`, body);
export const assignWish = (wishId: number, body: { worker_id: number }) =>
  api.post<Wish>(`/wishes/${wishId}/assign/`, body);
/** 維護人員回報完成種植；後端建立新路樹並把 new_tree_id 寫回許願。 */
export const plantWish = (wishId: number, body: PlantInput) => api.post<Wish>(`/wishes/${wishId}/plant/`, body);

// ---------------------------------------------------------------- 維護人員 / 範圍

export const listWorkers = (query: { zipcode?: string } = {}) =>
  api.get<Worker[]>(`/accounts/workers/${qs({ ...query })}`);

/** 維護人員讀取自己的服務範圍。 */
export const getMyArea = () => api.get<Worker>("/accounts/me/area/");
/** 維護人員自行設定範圍；area_source = admin 時後端回 403。 */
export const updateMyArea = (body: { zipcodes: string[] }) => api.put<Worker>("/accounts/me/area/", body);
/** 管理員指定某位維護人員的範圍，並鎖定其自行修改權限。 */
export const updateWorkerArea = (userId: number, body: { zipcodes: string[] }) =>
  api.put<Worker>(`/accounts/workers/${userId}/area/`, body);
/** 管理員解除鎖定，改回由維護人員自行設定。 */
export const unlockWorkerArea = (userId: number) => api.post<Worker>(`/accounts/workers/${userId}/area/unlock/`);
