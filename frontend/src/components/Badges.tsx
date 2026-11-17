import type { Health, TaskStatus } from "../api/trees";

const HEALTH_CLASS: Record<Health, string> = {
  normal: "status-normal",
  attention: "status-attention",
  danger: "status-danger",
  dead: "",
};

export function HealthBadge({ value, label }: { value: Health; label: string }) {
  return <span className={`badge ${HEALTH_CLASS[value]}`}>{label}</span>;
}

const TASK_CLASS: Record<TaskStatus, string> = {
  pending: "status-attention",
  in_progress: "status-pending",
  done: "status-succeeded",
  cancelled: "",
};

export function TaskStatusBadge({ value, label }: { value: TaskStatus; label: string }) {
  return <span className={`badge ${TASK_CLASS[value]}`}>{label}</span>;
}
