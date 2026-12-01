/**
 * Mock 模式的種子資料。
 *
 * 每個陣列對應資料字典中的一張資料表，欄位名稱與型別刻意與資料表一致，
 * 方便後端實作時直接拿來當測試資料。關聯一律用編號（id）串接，
 * 由 mock/server.ts 負責 JOIN 成 API 回應格式。
 */

import type {
  AccountStatus,
  AdoptionEndReason,
  AreaSource,
  CareLogStatus,
  EmploymentType,
  MaintResultStatus,
  Role,
  RootAggressiveness,
  TicketStatus,
  TicketType,
  TreeHealth,
  TreeStatus,
  WishStatus,
} from "../types";

/** n 天前的 ISO 時間字串。 */
export function daysAgo(n: number, hour = 10, minute = 0): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  d.setHours(hour, minute, 0, 0);
  return d.toISOString();
}

/** n 天前（或之後，負數）的日期字串 YYYY-MM-DD。 */
export function dateAgo(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
}

// ---------------------------------------------------------------- USERS

export interface UserRow {
  user_id: number;
  name: string;
  email: string;
  password: string;
  last_login: string | null;
  role: Role;
  account_status: AccountStatus;
}

export const users: UserRow[] = [
  { user_id: 1, name: "王小明", email: "user@example.com", password: "demo1234", last_login: daysAgo(0, 9), role: "general", account_status: "active" },
  { user_id: 2, name: "陳怡君", email: "yijun@example.com", password: "demo1234", last_login: daysAgo(2, 20), role: "general", account_status: "active" },
  { user_id: 3, name: "林志豪", email: "maintain@example.com", password: "demo1234", last_login: daysAgo(0, 8), role: "worker", account_status: "active" },
  { user_id: 4, name: "黃美玲", email: "meiling@example.com", password: "demo1234", last_login: daysAgo(1, 8), role: "worker", account_status: "active" },
  { user_id: 5, name: "吳承翰", email: "admin@example.com", password: "demo1234", last_login: daysAgo(0, 8), role: "admin", account_status: "active" },
  { user_id: 6, name: "李大華", email: "dahua@example.com", password: "demo1234", last_login: daysAgo(9, 21), role: "general", account_status: "active" },
  { user_id: 7, name: "周品妤", email: "pinyu@example.com", password: "demo1234", last_login: daysAgo(5, 13), role: "general", account_status: "active" },
  { user_id: 8, name: "鄭宇翔", email: "yuxiang@example.com", password: "demo1234", last_login: null, role: "worker", account_status: "active" },
];

// ---------------------------------------------------------------- WORKER

export interface WorkerRow {
  user_id: number;
  employment_type: EmploymentType;
  area_source: AreaSource;
  area_set_by: number | null;
  area_set_at: string | null;
}

export const workers: WorkerRow[] = [
  { user_id: 3, employment_type: "staff", area_source: "self", area_set_by: null, area_set_at: daysAgo(40) },
  { user_id: 4, employment_type: "contracted", area_source: "admin", area_set_by: 5, area_set_at: daysAgo(12) },
  { user_id: 8, employment_type: "staff", area_source: "self", area_set_by: null, area_set_at: null },
];

// ---------------------------------------------------------------- WORKER_AREA

export interface WorkerAreaRow {
  user_id: number;
  zipcode: string;
}

export const workerAreas: WorkerAreaRow[] = [
  { user_id: 3, zipcode: "10025" },
  { user_id: 3, zipcode: "10031" },
  { user_id: 4, zipcode: "11201" },
  { user_id: 4, zipcode: "11215" },
  { user_id: 4, zipcode: "11372" },
  { user_id: 8, zipcode: "10457" },
];

// ---------------------------------------------------------------- ZIPCODE

export interface ZipcodeRow {
  zipcode: string;
  borough: string;
}

export const zipcodes: ZipcodeRow[] = [
  { zipcode: "10025", borough: "Manhattan" },
  { zipcode: "10031", borough: "Manhattan" },
  { zipcode: "10457", borough: "Bronx" },
  { zipcode: "11201", borough: "Brooklyn" },
  { zipcode: "11215", borough: "Brooklyn" },
  { zipcode: "11372", borough: "Queens" },
];

// ---------------------------------------------------------------- SPECIES_TRAIT

export interface SpeciesRow {
  spc_common: string;
  mature_height: number | null;
  root_aggressiveness: RootAggressiveness | null;
  near_wire_ok: boolean;
}

export const species: SpeciesRow[] = [
  { spc_common: "American linden", mature_height: 21.0, root_aggressiveness: "medium", near_wire_ok: false },
  { spc_common: "Callery pear", mature_height: 9.0, root_aggressiveness: "low", near_wire_ok: true },
  { spc_common: "Ginkgo", mature_height: 24.0, root_aggressiveness: "low", near_wire_ok: false },
  { spc_common: "Honeylocust", mature_height: 20.0, root_aggressiveness: "low", near_wire_ok: true },
  { spc_common: "Japanese zelkova", mature_height: 18.0, root_aggressiveness: "medium", near_wire_ok: false },
  { spc_common: "London planetree", mature_height: 30.0, root_aggressiveness: "high", near_wire_ok: false },
  { spc_common: "Northern red oak", mature_height: 27.0, root_aggressiveness: "high", near_wire_ok: false },
  { spc_common: "Pin oak", mature_height: 22.0, root_aggressiveness: "medium", near_wire_ok: false },
  { spc_common: "Red maple", mature_height: 15.0, root_aggressiveness: "medium", near_wire_ok: true },
  { spc_common: "Sophora", mature_height: 12.0, root_aggressiveness: "low", near_wire_ok: true },
];

// ---------------------------------------------------------------- TREES

export interface TreeRow {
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
  is_active: boolean;
  removed_at: string | null;
}

function tree(
  tree_id: number,
  spc_common: string | null,
  zipcode: string,
  address: string,
  latitude: number,
  longitude: number,
  extra: Partial<TreeRow> = {},
): TreeRow {
  return {
    tree_id,
    spc_common,
    zipcode,
    address,
    latitude,
    longitude,
    status: "Alive",
    health: "Good",
    root_stone: false,
    trunk_wire: false,
    brch_light: false,
    brch_shoe: false,
    adoption_open: true,
    is_active: true,
    removed_at: null,
    ...extra,
  };
}

export const trees: TreeRow[] = [
  tree(180683, "London planetree", "10025", "108 WEST 104 STREET", 40.797, -73.964, { health: "Fair", root_stone: true }),
  tree(200540, "Honeylocust", "10025", "147 WEST 105 STREET", 40.798, -73.965),
  tree(204026, "Honeylocust", "10025", "390 CENTRAL PARK WEST", 40.796, -73.962, { health: "Fair" }),
  tree(204337, "American linden", "10025", "1015 AMSTERDAM AVENUE", 40.802, -73.963, { health: "Poor", trunk_wire: true, adoption_open: false }),
  tree(189565, "Ginkgo", "10025", "66 WEST 106 STREET", 40.799, -73.961),
  tree(190422, "Pin oak", "10031", "501 WEST 143 STREET", 40.823, -73.950, { health: "Fair", brch_light: true }),
  tree(190426, "Japanese zelkova", "10031", "3333 BROADWAY", 40.822, -73.952),
  tree(208649, "Callery pear", "10031", "620 WEST 141 STREET", 40.826, -73.949, { health: "Poor" }),
  tree(209652, "Red maple", "10031", "285 CONVENT AVENUE", 40.820, -73.948, { status: "Stump", health: null, adoption_open: false }),
  tree(192755, "London planetree", "11201", "100 CLINTON STREET", 40.692, -73.993, { root_stone: true }),
  tree(192762, "Sophora", "11201", "55 PIERREPONT STREET", 40.695, -73.994, { health: "Fair" }),
  tree(193781, "Honeylocust", "11201", "22 HENRY STREET", 40.699, -73.992),
  tree(194320, "Northern red oak", "11201", "370 JAY STREET", 40.692, -73.987, { health: "Fair", brch_shoe: true }),
  tree(196124, "Callery pear", "11215", "483 7 AVENUE", 40.665, -73.983),
  tree(196507, "Japanese zelkova", "11215", "250 PROSPECT PARK WEST", 40.660, -73.980, { health: "Fair" }),
  tree(197230, "Red maple", "11215", "121 8 STREET", 40.671, -73.986, { health: "Poor", root_stone: true, trunk_wire: true }),
  tree(198043, "Ginkgo", "11215", "600 UNION STREET", 40.677, -73.985),
  tree(201118, "London planetree", "11372", "3404 82 STREET", 40.751, -73.885, { health: "Fair" }),
  tree(201250, "Pin oak", "11372", "7701 37 AVENUE", 40.749, -73.891),
  tree(202876, "Honeylocust", "11372", "9023 ROOSEVELT AVENUE", 40.748, -73.878, { adoption_open: false }),
  tree(205521, "American linden", "10457", "1890 GRAND CONCOURSE", 40.848, -73.904, { health: "Fair" }),
  tree(205538, "Callery pear", "10457", "2155 WEBSTER AVENUE", 40.852, -73.898, { health: "Poor", brch_light: true }),
  tree(206014, "Sophora", "10457", "500 EAST 176 STREET", 40.846, -73.901, { status: "Dead", health: "Poor", adoption_open: false }),
  tree(188991, "Pin oak", "10025", "230 WEST 107 STREET", 40.801, -73.967, { is_active: false, removed_at: daysAgo(60), adoption_open: false, status: "Stump" }),
  // 由許願 #8004 種植後新增的路樹
  tree(210441, "Sophora", "10031", "500 WEST 143 STREET", 40.8232, -73.9502),
];

// ---------------------------------------------------------------- ISSUE_TICKET

export interface TicketRow {
  ticket_id: number;
  tree_id: number;
  ticket_type: TicketType;
  issue_type: string;
  description: string | null;
  reporter_id: number | null;
  created_at: string;
  accepted_by: number | null;
  accepted_at: string | null;
  status: TicketStatus;
  resolved_at: string | null;
  /** 取消紀錄；種子資料省略時視為 null */
  cancelled_by?: number | null;
  cancelled_at?: string | null;
  cancel_reason?: string | null;
}

export const tickets: TicketRow[] = [
  {
    ticket_id: 1001, tree_id: 180683, ticket_type: "report", issue_type: "枝條斷裂",
    description: "颱風過後主幹西側有一根大枝條斷裂垂掛，位置就在人行道上方，擔心會砸到行人。",
    reporter_id: 1, created_at: daysAgo(28), accepted_by: 5, accepted_at: daysAgo(27), status: "accepted", resolved_at: daysAgo(20),
  },
  {
    ticket_id: 1002, tree_id: 197230, ticket_type: "report", issue_type: "根部隆起",
    description: "根部把人行道磚塊頂起約五公分，推嬰兒車經過會卡住。",
    reporter_id: 2, created_at: daysAgo(21), accepted_by: 5, accepted_at: daysAgo(20), status: "accepted", resolved_at: null,
  },
  {
    ticket_id: 1003, tree_id: 190422, ticket_type: "report", issue_type: "枝條碰觸電線",
    description: "樹冠上方枝條已經碰到路燈與電線，夜間風大時會摩擦出聲。",
    reporter_id: null, created_at: daysAgo(14), accepted_by: 5, accepted_at: daysAgo(13), status: "accepted", resolved_at: null,
  },
  {
    ticket_id: 1004, tree_id: 205538, ticket_type: "report", issue_type: "病蟲害",
    description: "樹葉大面積枯黃捲曲，樹皮上有不明蟲孔，疑似蟲害。",
    reporter_id: 2, created_at: daysAgo(6), accepted_by: null, accepted_at: null, status: "submitted", resolved_at: null,
  },
  {
    ticket_id: 1005, tree_id: 192755, ticket_type: "report", issue_type: "樹穴環境髒亂",
    description: "樹穴長期堆放垃圾與菸蒂，希望安排清理。",
    reporter_id: 1, created_at: daysAgo(4), accepted_by: null, accepted_at: null, status: "submitted", resolved_at: null,
  },
  {
    ticket_id: 1006, tree_id: 204337, ticket_type: "report", issue_type: "樹木傾倒",
    description: "整棵樹明顯往馬路方向傾斜，底部土壤出現裂縫。",
    reporter_id: null, created_at: daysAgo(3), accepted_by: null, accepted_at: null, status: "submitted", resolved_at: null,
  },
  {
    ticket_id: 1007, tree_id: 196507, ticket_type: "scheduled", issue_type: "定期修剪",
    description: "季度例行修剪與樹穴整理。",
    reporter_id: null, created_at: daysAgo(10), accepted_by: 5, accepted_at: daysAgo(10), status: "accepted", resolved_at: null,
  },
  {
    ticket_id: 1008, tree_id: 201118, ticket_type: "scheduled", issue_type: "定期修剪",
    description: "季度例行修剪，重點處理低垂枝條。",
    reporter_id: null, created_at: daysAgo(9), accepted_by: 5, accepted_at: daysAgo(9), status: "accepted", resolved_at: null,
  },
  {
    ticket_id: 1009, tree_id: 206014, ticket_type: "report", issue_type: "樹木枯死",
    description: "整棵樹沒有任何新葉，樹皮剝落，應該已經枯死。",
    reporter_id: 7, created_at: daysAgo(18), accepted_by: 5, accepted_at: daysAgo(17), status: "accepted", resolved_at: daysAgo(11),
  },
  {
    ticket_id: 1010, tree_id: 194320, ticket_type: "report", issue_type: "其他",
    description: "樹上掛著好幾雙鞋子，希望可以移除。",
    reporter_id: 7, created_at: daysAgo(16), accepted_by: 5, accepted_at: daysAgo(15), status: "rejected", resolved_at: null,
  },
  {
    ticket_id: 1011, tree_id: 209652, ticket_type: "report", issue_type: "樹木枯死",
    description: "只剩樹樁，希望評估是否移除或補植。",
    reporter_id: 6, created_at: daysAgo(30), accepted_by: 5, accepted_at: daysAgo(29), status: "accepted", resolved_at: null,
  },
  {
    ticket_id: 1012, tree_id: 189565, ticket_type: "report", issue_type: "樹穴環境髒亂",
    description: "認養人長期未整理，樹穴雜草叢生。",
    reporter_id: 2, created_at: daysAgo(12), accepted_by: 5, accepted_at: daysAgo(11), status: "accepted", resolved_at: daysAgo(5),
  },
];

// ---------------------------------------------------------------- TICKET_PHOTO

export interface TicketPhotoRow {
  ticket_id: number;
  photo_url: string;
}

export const ticketPhotos: TicketPhotoRow[] = [
  { ticket_id: 1001, photo_url: "uploads/tickets/1001-branch-1.jpg" },
  { ticket_id: 1001, photo_url: "uploads/tickets/1001-branch-2.jpg" },
  { ticket_id: 1002, photo_url: "uploads/tickets/1002-root.jpg" },
  { ticket_id: 1003, photo_url: "uploads/tickets/1003-wire.jpg" },
  { ticket_id: 1004, photo_url: "uploads/tickets/1004-pest-1.jpg" },
  { ticket_id: 1004, photo_url: "uploads/tickets/1004-pest-2.jpg" },
  { ticket_id: 1006, photo_url: "uploads/tickets/1006-lean.jpg" },
  { ticket_id: 1009, photo_url: "uploads/tickets/1009-dead.jpg" },
];

// ---------------------------------------------------------------- ASSIGNMENT

export interface AssignmentRow {
  assignment_id: number;
  ticket_id: number;
  assignee_id: number;
  assigned_by: number;
  assigned_at: string;
  due_date: string;
}

export const assignments: AssignmentRow[] = [
  { assignment_id: 2001, ticket_id: 1001, assignee_id: 3, assigned_by: 5, assigned_at: daysAgo(27), due_date: dateAgo(22) },
  { assignment_id: 2002, ticket_id: 1002, assignee_id: 4, assigned_by: 5, assigned_at: daysAgo(20), due_date: dateAgo(13) },
  { assignment_id: 2003, ticket_id: 1003, assignee_id: 3, assigned_by: 5, assigned_at: daysAgo(13), due_date: dateAgo(-2) },
  { assignment_id: 2004, ticket_id: 1007, assignee_id: 4, assigned_by: 5, assigned_at: daysAgo(10), due_date: dateAgo(-5) },
  { assignment_id: 2005, ticket_id: 1008, assignee_id: 4, assigned_by: 5, assigned_at: daysAgo(9), due_date: dateAgo(-1) },
  { assignment_id: 2006, ticket_id: 1009, assignee_id: 8, assigned_by: 5, assigned_at: daysAgo(17), due_date: dateAgo(12) },
  { assignment_id: 2007, ticket_id: 1011, assignee_id: 3, assigned_by: 5, assigned_at: daysAgo(29), due_date: dateAgo(-3) },
  // 認養人自行處理所認養樹木的案件
  { assignment_id: 2008, ticket_id: 1012, assignee_id: 1, assigned_by: 5, assigned_at: daysAgo(11), due_date: dateAgo(4) },
];

// ---------------------------------------------------------------- MAINT_RESULT

export interface MaintResultRow {
  result_id: number;
  assignment_id: number;
  work_date: string;
  content: string;
  note: string | null;
  submitted_at: string;
  reviewed_at: string | null;
  status: MaintResultStatus;
  reviewed_by: number | null;
  review_comment: string | null;
}

export const maintResults: MaintResultRow[] = [
  {
    result_id: 3001, assignment_id: 2001, work_date: dateAgo(24),
    content: "已鋸除斷裂枝條並清運，傷口塗布保護劑。", note: "現場以三角錐管制約一小時。",
    submitted_at: daysAgo(24), reviewed_at: daysAgo(23), status: "approved", reviewed_by: 5, review_comment: "照片清楚，確認完成。",
  },
  {
    result_id: 3002, assignment_id: 2002, work_date: dateAgo(16),
    content: "初步修剪淺層根系並回填土壤。", note: null,
    submitted_at: daysAgo(16), reviewed_at: daysAgo(15), status: "need_more", reviewed_by: 5,
    review_comment: "人行道磚塊尚未復原，請補做鋪面並重新拍照。",
  },
  {
    result_id: 3003, assignment_id: 2006, work_date: dateAgo(13),
    content: "確認樹木已枯死，移除地上部並保留樹樁待後續評估。", note: "建議列入補植名單。",
    submitted_at: daysAgo(13), reviewed_at: daysAgo(12), status: "approved", reviewed_by: 5, review_comment: "同意，已更新樹木狀態。",
  },
  {
    result_id: 3004, assignment_id: 2004, work_date: dateAgo(2),
    content: "完成季度修剪，疏枝約兩成，清運枝葉三袋。", note: null,
    submitted_at: daysAgo(2), reviewed_at: null, status: "pending", reviewed_by: null, review_comment: null,
  },
  {
    result_id: 3005, assignment_id: 2008, work_date: dateAgo(6),
    content: "清除樹穴雜草與垃圾，補充覆蓋土。", note: "後續會每週巡視。",
    submitted_at: daysAgo(6), reviewed_at: daysAgo(5), status: "approved", reviewed_by: 5, review_comment: "處理確實。",
  },
];

// ---------------------------------------------------------------- RESULT_PHOTO

export interface ResultPhotoRow {
  result_id: number;
  photo_url: string;
}

export const resultPhotos: ResultPhotoRow[] = [
  { result_id: 3001, photo_url: "uploads/results/3001-after-1.jpg" },
  { result_id: 3001, photo_url: "uploads/results/3001-after-2.jpg" },
  { result_id: 3002, photo_url: "uploads/results/3002-after.jpg" },
  { result_id: 3003, photo_url: "uploads/results/3003-after.jpg" },
  { result_id: 3004, photo_url: "uploads/results/3004-after-1.jpg" },
  { result_id: 3005, photo_url: "uploads/results/3005-after.jpg" },
];

// ---------------------------------------------------------------- ADOPTION_APPLICATION

export interface ApplicationRow {
  application_id: number;
  user_id: number;
  tree_id: number;
  applied_at: string;
  status: "submitted" | "approved" | "rejected";
  reviewed_by: number | null;
  reviewed_at: string | null;
  review_note: string | null;
}

export const applications: ApplicationRow[] = [
  { application_id: 4001, user_id: 1, tree_id: 189565, applied_at: daysAgo(120), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(118), review_note: "申請人住在同一條街，核准。" },
  { application_id: 4002, user_id: 1, tree_id: 200540, applied_at: daysAgo(95), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(94), review_note: "過往紀錄良好。" },
  { application_id: 4003, user_id: 6, tree_id: 196124, applied_at: daysAgo(150), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(149), review_note: "核准。" },
  { application_id: 4004, user_id: 7, tree_id: 198043, applied_at: daysAgo(80), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(79), review_note: "核准。" },
  { application_id: 4005, user_id: 2, tree_id: 192762, applied_at: daysAgo(5), status: "submitted", reviewed_by: null, reviewed_at: null, review_note: null },
  { application_id: 4006, user_id: 7, tree_id: 193781, applied_at: daysAgo(3), status: "submitted", reviewed_by: null, reviewed_at: null, review_note: null },
  { application_id: 4007, user_id: 6, tree_id: 201250, applied_at: daysAgo(2), status: "submitted", reviewed_by: null, reviewed_at: null, review_note: null },
  { application_id: 4008, user_id: 2, tree_id: 204026, applied_at: daysAgo(40), status: "rejected", reviewed_by: 5, reviewed_at: daysAgo(38), review_note: "同時申請數量過多，請先完成現有認養。" },
  { application_id: 4009, user_id: 6, tree_id: 205521, applied_at: daysAgo(200), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(199), review_note: "核准。" },
];

// ---------------------------------------------------------------- SUSPENSION

export interface SuspensionRow {
  suspension_id: number;
  user_id: number;
  reason: string;
  suspended_by: number;
  suspended_at: string;
  /** 復權紀錄；種子資料省略時視為停權中 */
  lifted_at?: string | null;
  lifted_by?: number | null;
  lift_reason?: string | null;
}

export const suspensions: SuspensionRow[] = [
  { suspension_id: 5001, user_id: 6, reason: "連續三個月未提交維護日誌，且樹木因疏於照護出現病蟲害。", suspended_by: 5, suspended_at: daysAgo(15) },
];

// ---------------------------------------------------------------- ADOPTION

export interface AdoptionRow {
  application_id: number;
  adopted_at: string;
  released_at: string | null;
  end_reason: AdoptionEndReason | null;
  suspension_id: number | null;
}

export const adoptions: AdoptionRow[] = [
  { application_id: 4001, adopted_at: daysAgo(118), released_at: null, end_reason: null, suspension_id: null },
  { application_id: 4002, adopted_at: daysAgo(94), released_at: null, end_reason: null, suspension_id: null },
  { application_id: 4003, adopted_at: daysAgo(149), released_at: daysAgo(15), end_reason: "suspended", suspension_id: 5001 },
  { application_id: 4004, adopted_at: daysAgo(79), released_at: null, end_reason: null, suspension_id: null },
  { application_id: 4009, adopted_at: daysAgo(199), released_at: daysAgo(15), end_reason: "suspended", suspension_id: 5001 },
];

// ---------------------------------------------------------------- CARE_LOG

export interface CareLogRow {
  log_id: number;
  application_id: number;
  work_date: string;
  content: string;
  note: string | null;
  submitted_at: string;
  status: CareLogStatus;
  reviewed_by: number | null;
  reviewed_at: string | null;
  points_earned: number;
}

export const careLogs: CareLogRow[] = [
  { log_id: 6001, application_id: 4001, work_date: dateAgo(100), content: "澆水兩桶，清除樹穴落葉。", note: null, submitted_at: daysAgo(100), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(99), points_earned: 10 },
  { log_id: 6002, application_id: 4001, work_date: dateAgo(70), content: "澆水、除草，補充覆蓋物。", note: "土壤偏乾。", submitted_at: daysAgo(70), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(69), points_earned: 10 },
  { log_id: 6003, application_id: 4001, work_date: dateAgo(35), content: "澆水並清理周邊垃圾。", note: null, submitted_at: daysAgo(35), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(34), points_earned: 10 },
  { log_id: 6004, application_id: 4001, work_date: dateAgo(4), content: "澆水、鬆土，檢查樹幹無異狀。", note: null, submitted_at: daysAgo(4), status: "submitted", reviewed_by: null, reviewed_at: null, points_earned: 0 },
  { log_id: 6005, application_id: 4002, work_date: dateAgo(80), content: "澆水與除草。", note: null, submitted_at: daysAgo(80), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(79), points_earned: 10 },
  { log_id: 6006, application_id: 4002, work_date: dateAgo(45), content: "澆水、清除纏繞在樹幹的塑膠繩。", note: null, submitted_at: daysAgo(45), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(44), points_earned: 15 },
  { log_id: 6007, application_id: 4002, work_date: dateAgo(8), content: "澆水。", note: "只拍了一張遠照。", submitted_at: daysAgo(8), status: "rejected", reviewed_by: 5, reviewed_at: daysAgo(7), points_earned: 0 },
  { log_id: 6008, application_id: 4004, work_date: dateAgo(60), content: "澆水、除草、檢查支架。", note: null, submitted_at: daysAgo(60), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(59), points_earned: 10 },
  { log_id: 6009, application_id: 4004, work_date: dateAgo(25), content: "澆水並更換鬆脫的支架綁帶。", note: null, submitted_at: daysAgo(25), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(24), points_earned: 15 },
  { log_id: 6010, application_id: 4004, work_date: dateAgo(2), content: "澆水、清理落葉。", note: null, submitted_at: daysAgo(2), status: "submitted", reviewed_by: null, reviewed_at: null, points_earned: 0 },
  { log_id: 6011, application_id: 4003, work_date: dateAgo(140), content: "澆水。", note: null, submitted_at: daysAgo(140), status: "approved", reviewed_by: 5, reviewed_at: daysAgo(139), points_earned: 10 },
];

// ---------------------------------------------------------------- LOG_PHOTO

export interface LogPhotoRow {
  log_id: number;
  photo_url: string;
}

export const logPhotos: LogPhotoRow[] = [
  { log_id: 6001, photo_url: "uploads/logs/6001.jpg" },
  { log_id: 6002, photo_url: "uploads/logs/6002.jpg" },
  { log_id: 6003, photo_url: "uploads/logs/6003.jpg" },
  { log_id: 6004, photo_url: "uploads/logs/6004-1.jpg" },
  { log_id: 6004, photo_url: "uploads/logs/6004-2.jpg" },
  { log_id: 6005, photo_url: "uploads/logs/6005.jpg" },
  { log_id: 6006, photo_url: "uploads/logs/6006.jpg" },
  { log_id: 6007, photo_url: "uploads/logs/6007.jpg" },
  { log_id: 6008, photo_url: "uploads/logs/6008.jpg" },
  { log_id: 6009, photo_url: "uploads/logs/6009.jpg" },
  { log_id: 6010, photo_url: "uploads/logs/6010.jpg" },
];

// ---------------------------------------------------------------- VIOLATION

export interface ViolationRow {
  violation_id: number;
  application_id: number;
  ticket_id: number | null;
  reason: string;
  points_deducted: number;
  recorded_by: number;
  recorded_at: string;
}

export const violations: ViolationRow[] = [
  { violation_id: 7001, application_id: 4003, ticket_id: null, reason: "連續兩期未提交維護日誌。", points_deducted: 10, recorded_by: 5, recorded_at: daysAgo(60) },
  { violation_id: 7002, application_id: 4003, ticket_id: null, reason: "第三期仍未提交維護日誌。", points_deducted: 15, recorded_by: 5, recorded_at: daysAgo(25) },
  { violation_id: 7003, application_id: 4009, ticket_id: null, reason: "長期未維護，樹穴雜草與垃圾堆積。", points_deducted: 10, recorded_by: 5, recorded_at: daysAgo(30) },
  { violation_id: 7004, application_id: 4002, ticket_id: 1012, reason: "因疏於維護導致樹穴髒亂，經民眾回報。", points_deducted: 5, recorded_by: 5, recorded_at: daysAgo(10) },
];

// ---------------------------------------------------------------- WISH_REQUEST

export interface WishRow {
  wish_id: number;
  requester_id: number;
  wished_species: string;
  worker_id: number | null;
  new_tree_id: number | null;
  address: string;
  lat: number;
  lng: number;
  reviewed_by: number | null;
  reviewed_at: string | null;
  status: WishStatus;
  created_at: string;
}

export const wishes: WishRow[] = [
  { wish_id: 8001, requester_id: 1, wished_species: "Red maple", worker_id: 3, new_tree_id: null, address: "215 WEST 108 STREET", lat: 40.8015, lng: -73.9665, reviewed_by: 5, reviewed_at: daysAgo(12), status: "approved", created_at: daysAgo(14) },
  { wish_id: 8002, requester_id: 2, wished_species: "Ginkgo", worker_id: null, new_tree_id: null, address: "88 JORALEMON STREET", lat: 40.6925, lng: -73.9935, reviewed_by: null, reviewed_at: null, status: "submitted", created_at: daysAgo(5) },
  { wish_id: 8003, requester_id: 7, wished_species: "Honeylocust", worker_id: null, new_tree_id: null, address: "410 7 AVENUE", lat: 40.6662, lng: -73.9825, reviewed_by: null, reviewed_at: null, status: "submitted", created_at: daysAgo(2) },
  { wish_id: 8004, requester_id: 1, wished_species: "Sophora", worker_id: 3, new_tree_id: 210441, address: "500 WEST 143 STREET", lat: 40.8232, lng: -73.9502, reviewed_by: 5, reviewed_at: daysAgo(40), status: "planted", created_at: daysAgo(45) },
  { wish_id: 8005, requester_id: 6, wished_species: "London planetree", worker_id: null, new_tree_id: null, address: "1200 GRAND CONCOURSE", lat: 40.8371, lng: -73.9191, reviewed_by: 5, reviewed_at: daysAgo(20), status: "rejected", created_at: daysAgo(22) },
];
