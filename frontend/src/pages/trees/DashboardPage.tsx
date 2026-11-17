import { Link } from "react-router-dom";

import { getDashboard } from "../../api/trees";
import { HealthBadge } from "../../components/Badges";
import { useAsync } from "../../hooks";

export default function DashboardPage() {
  const [state] = useAsync(getDashboard, []);

  if (state.kind === "loading") return <p className="muted">載入中…</p>;
  if (state.kind === "error") return <p className="error">{state.message}</p>;
  const d = state.data;

  return (
    <section>
      <h1>總覽</h1>

      <div className="section">
        <h2>路樹</h2>
        <div className="metric-grid">
          <div className="metric hero">
            <span className="metric-label">存活路樹</span>
            <span className="metric-value">{d.tree_total}</span>
            <span className="metric-sub">已移除 {d.removed_total}</span>
          </div>
          {d.health.map((h) => (
            <Link key={h.value} className="metric" to={`/trees/list?health=${h.value}`}>
              <span className="metric-label">{h.label}</span>
              <span className="metric-value">{h.count}</span>
            </Link>
          ))}
        </div>
      </div>

      <div className="section">
        <h2>維護工單</h2>
        <div className="metric-grid">
          {d.tasks.map((t) => (
            <Link key={t.value} className="metric" to={`/trees/tasks?status=${t.value}`}>
              <span className="metric-label">{t.label}</span>
              <span className="metric-value">{t.count}</span>
            </Link>
          ))}
          <Link className="metric" to="/trees/tasks?open=1">
            <span className="metric-label">逾期未完成</span>
            <span className={`metric-value ${d.overdue_task_count ? "error" : ""}`}>{d.overdue_task_count}</span>
          </Link>
        </div>
      </div>

      <div className="section">
        <h2>最近巡查</h2>
        {d.recent_inspections.length === 0 ? (
          <p className="muted">尚無巡查紀錄</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>日期</th>
                  <th>樹籍編號</th>
                  <th>健康狀態</th>
                  <th>巡查人員</th>
                  <th>描述</th>
                </tr>
              </thead>
              <tbody>
                {d.recent_inspections.map((i) => (
                  <tr key={i.id}>
                    <td className="nowrap">{i.inspected_on}</td>
                    <td>
                      <Link to={`/trees/list/${i.tree}`}>{i.tree_code}</Link>
                    </td>
                    <td>
                      <HealthBadge value={i.health} label={i.health_display} />
                    </td>
                    <td>{i.inspector_name ?? "—"}</td>
                    <td>{i.notes || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
