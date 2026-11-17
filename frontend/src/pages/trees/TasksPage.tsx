import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { errorMessage } from "../../api/client";
import { getOptions, listTasks, updateTask, type MaintenanceTask, type TaskFilters } from "../../api/trees";
import { TaskStatusBadge } from "../../components/Badges";
import Pager from "../../components/Pager";
import { useAsync } from "../../hooks";

const today = () => new Date().toLocaleDateString("sv-SE");

export default function TasksPage() {
  const [params, setParams] = useSearchParams();
  const filters: TaskFilters = Object.fromEntries(
    ["status", "kind", "open", "page"].map((k) => [k, params.get(k) ?? ""]).filter(([, v]) => v),
  );
  const page = Number(filters.page ?? 1);
  const [tasks, reload] = useAsync(() => listTasks(filters), [params.toString()]);
  const [options] = useAsync(getOptions, []);
  const [error, setError] = useState<string | null>(null);

  function setFilter(name: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "page") next.delete("page");
    setParams(next);
  }

  async function changeStatus(task: MaintenanceTask, status: MaintenanceTask["status"]) {
    setError(null);
    try {
      await updateTask(task.id, { status });
      reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <section>
      <h1>維護工單</h1>

      <div className="toolbar">
        <label>
          狀態
          <select value={filters.status ?? ""} onChange={(e) => setFilter("status", e.target.value)}>
            <option value="">全部</option>
            {options.kind === "ok" &&
              options.data.task_status.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
          </select>
        </label>
        <label>
          類型
          <select value={filters.kind ?? ""} onChange={(e) => setFilter("kind", e.target.value)}>
            <option value="">全部</option>
            {options.kind === "ok" &&
              options.data.task_kind.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
          </select>
        </label>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={filters.open === "1"}
            onChange={(e) => setFilter("open", e.target.checked ? "1" : "")}
          />
          只顯示未完成
        </label>
      </div>

      {error && <p className="error">{error}</p>}
      {tasks.kind === "loading" && <p className="muted">載入中…</p>}
      {tasks.kind === "error" && <p className="error">{tasks.message}</p>}
      {tasks.kind === "ok" &&
        (tasks.data.results.length === 0 ? (
          <div className="card empty">沒有符合條件的工單</div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>樹籍編號</th>
                    <th>路段</th>
                    <th>類型</th>
                    <th>優先</th>
                    <th>狀態</th>
                    <th>預定日期</th>
                    <th>負責人</th>
                    <th className="actions">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.data.results.map((k) => {
                    const overdue =
                      (k.status === "pending" || k.status === "in_progress") &&
                      k.scheduled_on !== null &&
                      k.scheduled_on < today();
                    return (
                      <tr key={k.id} className={overdue ? "highlight" : undefined}>
                        <td>{k.id}</td>
                        <td>
                          <Link to={`/trees/list/${k.tree}`}>{k.tree_code}</Link>
                        </td>
                        <td>{k.road_name}</td>
                        <td>{k.kind_display}</td>
                        <td>{k.priority_display}</td>
                        <td>
                          <TaskStatusBadge value={k.status} label={k.status_display} />
                        </td>
                        <td className="nowrap">
                          {k.scheduled_on ?? "—"}
                          {overdue && <span className="tag danger">逾期</span>}
                        </td>
                        <td>{k.assignee_name ?? "—"}</td>
                        <td className="actions">
                          <div>
                            {k.status === "pending" && (
                              <button className="btn small" onClick={() => changeStatus(k, "in_progress")}>
                                開始處理
                              </button>
                            )}
                            {(k.status === "pending" || k.status === "in_progress") && (
                              <button className="btn small primary" onClick={() => changeStatus(k, "done")}>
                                完成
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <Pager page={page} count={tasks.data.count} onChange={(p) => setFilter("page", String(p))} />
          </>
        ))}
    </section>
  );
}
