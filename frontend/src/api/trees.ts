import { api } from "./client";

// ---------- 型別 ----------

export interface Option<T = string> {
  value: T;
  label: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export type Health = "normal" | "attention" | "danger" | "dead";
export type TaskStatus = "pending" | "in_progress" | "done" | "cancelled";

export interface District {
  id: number;
  name: string;
  code: string;
  road_count: number;
}

export interface Road {
  id: number;
  district: number;
  district_name: string;
  name: string;
  length_m: number | null;
  tree_count: number;
}

export interface Species {
  id: number;
  common_name: string;
  scientific_name: string;
  pruning_cycle_months: number;
  notes: string;
  tree_count: number;
}

export interface Tree {
  id: number;
  code: string;
  species: number;
  species_name: string;
  road: number;
  road_name: string;
  district_name: string;
  latitude: string | null;
  longitude: string | null;
  height_m: string | null;
  dbh_cm: string | null;
  planted_on: string | null;
  health: Health;
  health_display: string;
  status: "active" | "removed";
  status_display: string;
  notes: string;
  last_inspected_on: string | null;
  open_task_count: number;
}

export interface Inspection {
  id: number;
  tree: number;
  tree_code: string;
  inspector_name: string | null;
  inspected_on: string;
  health: Health;
  health_display: string;
  has_pests: boolean;
  is_leaning: boolean;
  has_broken_branches: boolean;
  notes: string;
}

export type InspectionInput = Pick<
  Inspection,
  "tree" | "inspected_on" | "health" | "has_pests" | "is_leaning" | "has_broken_branches" | "notes"
>;

export interface MaintenanceTask {
  id: number;
  tree: number;
  tree_code: string;
  road_name: string;
  inspection: number | null;
  kind: string;
  kind_display: string;
  priority: number;
  priority_display: string;
  status: TaskStatus;
  status_display: string;
  assignee_name: string | null;
  scheduled_on: string | null;
  completed_on: string | null;
  cost: string | null;
  description: string;
}

export interface Options {
  tree_health: Option<Health>[];
  tree_status: Option[];
  task_kind: Option[];
  task_priority: Option<number>[];
  task_status: Option<TaskStatus>[];
}

export interface Dashboard {
  tree_total: number;
  removed_total: number;
  health: (Option<Health> & { count: number })[];
  tasks: (Option<TaskStatus> & { count: number })[];
  overdue_task_count: number;
  recent_inspections: Inspection[];
}

// ---------- API ----------

const qs = (params: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const str = s.toString();
  return str ? `?${str}` : "";
};

export type TreeFilters = Partial<Record<"q" | "district" | "road" | "species" | "health" | "status" | "page", string>>;
export type TaskFilters = Partial<Record<"tree" | "status" | "kind" | "open" | "page", string>>;

export const getDashboard = () => api.get<Dashboard>("/trees/dashboard/");
export const getOptions = () => api.get<Options>("/trees/options/");
export const listDistricts = () => api.get<District[]>("/trees/districts/");
export const listRoads = (district?: string) => api.get<Road[]>(`/trees/roads/${qs({ district })}`);
export const listSpecies = () => api.get<Species[]>("/trees/species/");

export const listTrees = (f: TreeFilters = {}) => api.get<Paginated<Tree>>(`/trees/trees/${qs(f)}`);
export const getTree = (id: number | string) => api.get<Tree>(`/trees/trees/${id}/`);

export const listInspections = (f: { tree?: string; page?: string } = {}) =>
  api.get<Paginated<Inspection>>(`/trees/inspections/${qs(f)}`);
export const createInspection = (body: InspectionInput) => api.post<Inspection>("/trees/inspections/", body);

export const listTasks = (f: TaskFilters = {}) => api.get<Paginated<MaintenanceTask>>(`/trees/tasks/${qs(f)}`);
export const updateTask = (id: number, body: Partial<MaintenanceTask>) =>
  api.patch<MaintenanceTask>(`/trees/tasks/${id}/`, body);
