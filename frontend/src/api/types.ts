/**
 * 與資料字典（企畫書 2.3 節）對應的 TypeScript 型別。
 *
 * 命名規則：欄位名稱一律沿用資料表欄位，API 回傳時額外附上以 `_` 結尾的
 * 顯示用欄位（例如 `tree_address`、`reporter_name`），避免前端為了顯示
 * 一個名字而多打一次 API。
 *
 * 小數欄位（latitude / longitude / mature_height）以 number 傳遞，
 * 後端需設定 REST_FRAMEWORK = {"COERCE_DECIMAL_TO_STRING": False}。
 * 時間欄位一律為 ISO 8601 字串（DATETIME 含時區，DATE 為 YYYY-MM-DD）。
 */

// ---------------------------------------------------------------- 列舉

export type Role = "general" | "worker" | "admin";
export type AccountStatus = "active" | "disabled";
export type EmploymentType = "staff" | "contracted";
export type AreaSource = "self" | "admin";
export type RootAggressiveness = "low" | "medium" | "high";
export type TreeStatus = "Alive" | "Stump" | "Dead";
export type TreeHealth = "Good" | "Fair" | "Poor";
export type TicketType = "report" | "scheduled";
export type TicketStatus = "submitted" | "accepted" | "rejected" | "cancelled";
export type MaintResultStatus = "pending" | "approved" | "need_more";
export type ApplicationStatus = "submitted" | "approved" | "rejected";
export type AdoptionEndReason = "voluntary" | "suspended" | "tree_removed";
export type CareLogStatus = "submitted" | "approved" | "rejected";
export type WishStatus = "submitted" | "approved" | "planted" | "rejected";

/** 狀態標籤的語意色；對應 index.css 的 .pill-* */
export type Tone = "neutral" | "info" | "ok" | "warn" | "error";

// ---------------------------------------------------------------- 中文標籤

export const ROLE_LABEL: Record<Role, string> = {
  general: "一般使用者",
  worker: "維護人員",
  admin: "管理員",
};

export const ACCOUNT_STATUS_LABEL: Record<AccountStatus, string> = {
  active: "啟用",
  disabled: "停用",
};

export const EMPLOYMENT_TYPE_LABEL: Record<EmploymentType, string> = {
  staff: "志工",
  contracted: "外聘人員",
};

export const AREA_SOURCE_LABEL: Record<AreaSource, string> = {
  self: "自行設定",
  admin: "管理員指定",
};

export const ROOT_AGGRESSIVENESS_LABEL: Record<RootAggressiveness, string> = {
  low: "低",
  medium: "中",
  high: "高",
};

export const TREE_STATUS_LABEL: Record<TreeStatus, string> = {
  Alive: "存活",
  Stump: "樹樁",
  Dead: "死亡",
};

export const TREE_HEALTH_LABEL: Record<TreeHealth, string> = {
  Good: "良好",
  Fair: "普通",
  Poor: "不佳",
};

export const TICKET_TYPE_LABEL: Record<TicketType, string> = {
  report: "一般回報",
  scheduled: "定期維護",
};

export const TICKET_STATUS_LABEL: Record<TicketStatus, string> = {
  submitted: "待受理",
  accepted: "已受理",
  rejected: "不受理",
  cancelled: "已取消",
};

export const MAINT_RESULT_STATUS_LABEL: Record<MaintResultStatus, string> = {
  pending: "待檢查",
  approved: "通過",
  need_more: "需補件",
};

export const APPLICATION_STATUS_LABEL: Record<ApplicationStatus, string> = {
  submitted: "審核中",
  approved: "核准",
  rejected: "駁回",
};

export const ADOPTION_END_REASON_LABEL: Record<AdoptionEndReason, string> = {
  voluntary: "自願結束",
  suspended: "停權",
  tree_removed: "路樹移除",
};

export const CARE_LOG_STATUS_LABEL: Record<CareLogStatus, string> = {
  submitted: "審核中",
  approved: "通過",
  rejected: "駁回",
};

export const WISH_STATUS_LABEL: Record<WishStatus, string> = {
  submitted: "審核中",
  approved: "待種植",
  planted: "已種植",
  rejected: "駁回",
};

// ---------------------------------------------------------------- 標籤語意色

export const TREE_STATUS_TONE: Record<TreeStatus, Tone> = {
  Alive: "ok",
  Stump: "warn",
  Dead: "error",
};

export const TREE_HEALTH_TONE: Record<TreeHealth, Tone> = {
  Good: "ok",
  Fair: "warn",
  Poor: "error",
};

export const TICKET_STATUS_TONE: Record<TicketStatus, Tone> = {
  submitted: "info",
  accepted: "ok",
  rejected: "neutral",
  cancelled: "neutral",
};

export const MAINT_RESULT_STATUS_TONE: Record<MaintResultStatus, Tone> = {
  pending: "info",
  approved: "ok",
  need_more: "warn",
};

export const APPLICATION_STATUS_TONE: Record<ApplicationStatus, Tone> = {
  submitted: "info",
  approved: "ok",
  rejected: "error",
};

export const CARE_LOG_STATUS_TONE: Record<CareLogStatus, Tone> = {
  submitted: "info",
  approved: "ok",
  rejected: "error",
};

export const WISH_STATUS_TONE: Record<WishStatus, Tone> = {
  submitted: "info",
  approved: "warn",
  planted: "ok",
  rejected: "error",
};

/** 問題回報的常見類型；使用者也可自行輸入其他類型。 */
export const ISSUE_TYPES = [
  "枝條斷裂",
  "樹木傾倒",
  "病蟲害",
  "根部隆起",
  "枝條碰觸電線",
  "枝條遮蔽號誌",
  "樹穴環境髒亂",
  "樹木枯死",
  "其他",
] as const;

// ---------------------------------------------------------------- 共用

/** DRF PageNumberPagination 的標準格式。 */
export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

/** 下拉選單用的精簡使用者資料。 */
export interface UserBrief {
  user_id: number;
  name: string;
  email: string;
  role: Role;
}

// ---------------------------------------------------------------- USERS / WORKER

export interface User {
  user_id: number;
  name: string;
  email: string;
  role: Role;
  account_status: AccountStatus;
  last_login: string | null;
  /** role === "admin"，可進入 Django 管理後台 */
  is_staff: boolean;
}

/** 管理員檢視的使用者（GET /api/accounts/users/）；維護人員附人員類型。 */
export interface ManagedUser {
  user_id: number;
  name: string;
  email: string;
  role: Role;
  account_status: AccountStatus;
  last_login: string | null;
  employment_type: EmploymentType | null;
}

export interface ManagedUserInput {
  name: string;
  email: string;
  role: Role;
  account_status: AccountStatus;
  /** role === "worker" 時必填 */
  employment_type?: EmploymentType | null;
  /** 只在建立時使用；之後改用重設密碼 */
  password?: string;
}

export interface RegisterInput {
  name: string;
  email: string;
  password: string;
}

export interface Worker {
  user_id: number;
  name: string;
  email: string;
  employment_type: EmploymentType;
  area_source: AreaSource;
  area_set_by: number | null;
  area_set_by_name: string | null;
  area_set_at: string | null;
  /** WORKER_AREA 展開後的郵遞區號清單 */
  zipcodes: string[];
  /** 目前手上未完成的分派數，供管理員分派時參考 */
  open_assignments: number;
}

// ---------------------------------------------------------------- ZIPCODE / SPECIES / TREES

export interface Zipcode {
  zipcode: string;
  borough: string;
  tree_count: number;
}

/**
 * 帶有地理範圍的郵遞區號（GET /api/trees/zipcodes/?geo=true）。
 * 資料庫沒有郵遞區號邊界，中心為該區使用中路樹座標的平均值；沒有路樹時為 null。
 */
export interface ZipcodeGeo extends Zipcode {
  center_lat: number | null;
  center_lng: number | null;
}

export interface SpeciesTrait {
  spc_common: string;
  mature_height: number | null;
  root_aggressiveness: RootAggressiveness | null;
  near_wire_ok: boolean;
}

export interface Tree {
  tree_id: number;
  spc_common: string | null;
  zipcode: string;
  borough: string;
  address: string;
  latitude: number;
  longitude: number;
  status: TreeStatus;
  health: TreeHealth | null;
  root_stone: boolean;
  trunk_wire: boolean;
  brch_light: boolean;
  brch_shoe: boolean;
  adoption_open: boolean;
  is_active: boolean;
  removed_at: string | null;
  /** 目前是否有進行中的認養（released_at 為 NULL） */
  is_adopted: boolean;
  adopter_name: string | null;
  /** 尚未結案的問題案件數 */
  open_ticket_count: number;
}

/** 地圖標記用的精簡路樹（GET /api/trees/map/）。 */
export type MapTree = Pick<
  Tree,
  | "tree_id"
  | "latitude"
  | "longitude"
  | "spc_common"
  | "address"
  | "zipcode"
  | "status"
  | "health"
  | "adoption_open"
  | "is_active"
  | "is_adopted"
  | "open_ticket_count"
>;

export interface MapTreeResponse {
  count: number;
  /** 範圍內的路樹超過 limit，只回傳前 limit 棵 */
  truncated: boolean;
  results: MapTree[];
}

export interface TreeDetail extends Tree {
  species: SpeciesTrait | null;
  tickets: Ticket[];
  /** 歷次認養紀錄，最新在前 */
  adoptions: Adoption[];
}

export interface TreeInput {
  tree_id: number;
  spc_common: string | null;
  zipcode: string;
  address: string;
  latitude: number;
  longitude: number;
  status: TreeStatus;
  health: TreeHealth | null;
  root_stone: boolean;
  trunk_wire: boolean;
  brch_light: boolean;
  brch_shoe: boolean;
  adoption_open: boolean;
}

// ---------------------------------------------------------------- ISSUE_TICKET

export interface Ticket {
  ticket_id: number;
  tree_id: number;
  tree_address: string;
  tree_zipcode: string;
  tree_borough: string;
  tree_spc_common: string | null;
  ticket_type: TicketType;
  issue_type: string;
  description: string | null;
  /** NULL 表示匿名回報或定期維護 */
  reporter_id: number | null;
  reporter_name: string | null;
  created_at: string;
  accepted_by: number | null;
  accepted_by_name: string | null;
  accepted_at: string | null;
  status: TicketStatus;
  resolved_at: string | null;
  /** 取消紀錄（status = cancelled 時才有值）；回報人自行取消時，其他人看不到取消者 */
  cancelled_by: number | null;
  cancelled_by_name: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  /** 目前登入者能否取消：回報人（自己具名的回報）或管理員，且案件尚未結案 / 不受理 / 取消 */
  can_cancel: boolean;
  photos: string[];
  /** 歷次分派，最新在前 */
  assignments: Assignment[];
}

export interface TicketInput {
  tree_id: number;
  issue_type: string;
  description: string;
  photo_urls: string[];
  /** true 時後端將 reporter_id 存為 NULL，回報人無法追蹤進度 */
  anonymous: boolean;
}

/** 管理員建立定期維護案件 */
export interface ScheduledTicketInput {
  tree_id: number;
  issue_type: string;
  description: string;
}

// ---------------------------------------------------------------- ASSIGNMENT / MAINT_RESULT

export interface Assignment {
  assignment_id: number;
  ticket_id: number;
  assignee_id: number;
  assignee_name: string;
  assignee_role: Role;
  assigned_by: number;
  assigned_by_name: string;
  assigned_at: string;
  due_date: string;
  results: MaintResult[];
}

/** 處理人員的待辦清單項目：分派 + 案件摘要。 */
export interface AssignmentTask extends Assignment {
  issue_type: string;
  description: string | null;
  ticket_type: TicketType;
  tree_id: number;
  tree_address: string;
  tree_zipcode: string;
  ticket_photos: string[];
  /** 最新一筆維護結果的狀態；null 表示尚未提交 */
  latest_status: MaintResultStatus | null;
  /** 案件是否已由管理員確認完成 */
  resolved: boolean;
  /** 案件已被取消，不需再處理（列在「已完成」） */
  cancelled: boolean;
  cancel_reason: string | null;
  /** 案件已改派給其他人員，本分派不能再回報結果（列在「已完成」） */
  superseded?: boolean;
}

export interface MaintResult {
  result_id: number;
  assignment_id: number;
  work_date: string;
  content: string;
  note: string | null;
  submitted_at: string;
  reviewed_at: string | null;
  status: MaintResultStatus;
  reviewed_by: number | null;
  reviewed_by_name: string | null;
  review_comment: string | null;
  photos: string[];
}

/** 管理員檢查維護結果的清單項目。 */
export interface MaintResultReviewItem extends MaintResult {
  ticket_id: number;
  issue_type: string;
  tree_id: number;
  tree_address: string;
  assignee_name: string;
  due_date: string;
}

export interface MaintResultInput {
  work_date: string;
  content: string;
  note: string;
  photo_urls: string[];
}

// ---------------------------------------------------------------- 認養

export interface AdoptionApplication {
  application_id: number;
  user_id: number;
  user_name: string;
  tree_id: number;
  tree_address: string;
  tree_zipcode: string;
  tree_spc_common: string | null;
  applied_at: string;
  status: ApplicationStatus;
  reviewed_by: number | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  review_note: string | null;
}

/** 管理員審核申請時一併看到的申請人歷史紀錄。 */
export interface AdoptionApplicationReviewItem extends AdoptionApplication {
  applicant_current_adoptions: number;
  applicant_total_points: number;
  applicant_violation_count: number;
  /** 申請人目前停權中 */
  applicant_suspended: boolean;
  /** 申請人歷來停權次數（含已復權），供審核參考 */
  applicant_suspension_count: number;
}

export interface Adoption {
  application_id: number;
  user_id: number;
  user_name: string;
  tree_id: number;
  tree_address: string;
  tree_zipcode: string;
  tree_spc_common: string | null;
  adopted_at: string;
  released_at: string | null;
  end_reason: AdoptionEndReason | null;
  suspension_id: number | null;
  /** 彙總：已核准日誌積分 − 違規扣分（企畫書假設 A7，為衍生資料） */
  points_earned: number;
  points_deducted: number;
  net_points: number;
  log_count: number;
  violation_count: number;
  /** 最近一次已核准日誌的維護日期，供判斷是否久未提交 */
  last_log_date: string | null;
}

export interface CareLog {
  log_id: number;
  application_id: number;
  tree_id: number;
  tree_address: string;
  user_id: number;
  user_name: string;
  work_date: string;
  content: string;
  note: string | null;
  submitted_at: string;
  status: CareLogStatus;
  reviewed_by: number | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  points_earned: number;
  photos: string[];
}

export interface CareLogInput {
  application_id: number;
  work_date: string;
  content: string;
  note: string;
  photo_urls: string[];
}

export interface Violation {
  violation_id: number;
  application_id: number;
  tree_id: number;
  tree_address: string;
  user_id: number;
  user_name: string;
  ticket_id: number | null;
  reason: string;
  points_deducted: number;
  recorded_by: number;
  recorded_by_name: string;
  recorded_at: string;
}

export interface ViolationInput {
  application_id: number;
  ticket_id: number | null;
  reason: string;
  points_deducted: number;
}

export interface Suspension {
  suspension_id: number;
  user_id: number;
  user_name: string;
  reason: string;
  suspended_by: number;
  suspended_by_name: string;
  suspended_at: string;
  /** 本次停權終止的認養（application_id） */
  terminated_applications: number[];
  /** 仍在停權中（尚未復權） */
  is_active: boolean;
  /** 復權紀錄；停權中時皆為 null */
  lifted_at: string | null;
  lifted_by: number | null;
  lifted_by_name: string | null;
  lift_reason: string | null;
}

export interface SuspensionInput {
  user_id: number;
  reason: string;
  /** 要終止的認養；空陣列表示終止該使用者名下全部進行中的認養 */
  application_ids: number[];
}

/** 管理員停權管理頁的候選名單：違規較多的認養人。 */
export interface AdopterSummary {
  user_id: number;
  user_name: string;
  email: string;
  current_adoptions: number;
  total_points: number;
  violation_count: number;
  points_deducted: number;
  /** 最近一次違規時間 */
  last_violation_at: string | null;
  /** 目前停權中（有尚未復權的停權紀錄） */
  suspended: boolean;
  /** 歷來停權次數（含已復權） */
  suspension_count: number;
}

// ---------------------------------------------------------------- WISH_REQUEST

export interface Wish {
  wish_id: number;
  requester_id: number;
  requester_name: string;
  wished_species: string;
  worker_id: number | null;
  worker_name: string | null;
  new_tree_id: number | null;
  address: string;
  lat: number;
  lng: number;
  reviewed_by: number | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  status: WishStatus;
  created_at: string;
  /** 由 lat/lng 判定的郵遞區號，供管理員依維護範圍指定人員 */
  zipcode: string | null;
}

/** 地圖上進行中的許願（GET /api/wishes/map/），不含提出人資料。 */
export interface MapWish {
  wish_id: number;
  wished_species: string;
  lat: number;
  lng: number;
  status: WishStatus;
  /** 是否為目前使用者提出 */
  mine: boolean;
}

export interface WishInput {
  wished_species: string;
  address: string;
  lat: number;
  lng: number;
}

/** 維護人員回報完成種植時建立的新路樹 */
export interface PlantInput {
  tree_id: number;
  zipcode: string;
  address: string;
  latitude: number;
  longitude: number;
}

// ---------------------------------------------------------------- 儀表板

export interface GeneralStats {
  my_tickets: number;
  my_open_tickets: number;
  my_adoptions: number;
  my_pending_logs: number;
  my_tasks: number;
  my_wishes: number;
  net_points: number;
}

export interface WorkerStats {
  open_tasks: number;
  overdue_tasks: number;
  need_more_results: number;
  planting_tasks: number;
  area_count: number;
  area_source: AreaSource;
}

export interface AdminStats {
  pending_tickets: number;
  unassigned_tickets: number;
  pending_results: number;
  pending_applications: number;
  pending_logs: number;
  pending_wishes: number;
  overdue_assignments: number;
  active_adoptions: number;
  active_trees: number;
}

export interface Dashboard {
  general: GeneralStats | null;
  worker: WorkerStats | null;
  admin: AdminStats | null;
}
