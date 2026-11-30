import { Link } from "react-router-dom";

import { getDashboard } from "../api/endpoints";
import { AREA_SOURCE_LABEL } from "../api/types";
import { useAuth } from "../auth";
import { AsyncBlock, Metric, MetricGrid, PageHeader, Section } from "../components/ui";
import { useAsync } from "../lib/hooks";
import { signed } from "../lib/format";

export default function Home() {
  const { user, loading } = useAuth();
  if (loading) return <p className="muted">載入中…</p>;
  return user ? <Dashboard /> : <Welcome />;
}

/** 未登入時的說明頁。 */
function Welcome() {
  return (
    <>
      <PageHeader
        title="路樹維護系統"
        description="民眾回報路樹問題、申請認養並記錄照護情形；維護人員接收派工、回報處理結果；管理員審核案件、分派工作與管理認養。"
        actions={
          <div className="btn-row">
            <Link className="btn" to="/register">
              註冊帳號
            </Link>
            <Link className="btn primary" to="/login">
              登入
            </Link>
          </div>
        }
      />

      <Section title="這個系統可以做什麼">
        <div className="quick-grid">
          <QuickCard icon="🔍" to="/trees" title="查詢路樹" desc="依地區、樹種與健康狀態查詢每棵路樹的基本資料與案件紀錄" />
          <QuickCard icon="📣" to="/report" title="回報問題" desc="枝條斷裂、病蟲害、根部隆起等問題，可具名或匿名提出" />
          <QuickCard icon="🌱" to="/login" title="申請認養" desc="認養住家附近的路樹，定期提交維護日誌累積積分" />
          <QuickCard icon="✨" to="/login" title="種樹許願" desc="針對希望增設路樹的地點提出種植申請" />
        </div>
      </Section>
    </>
  );
}

/** 登入後依角色顯示待辦統計與快捷入口。 */
function Dashboard() {
  const { user } = useAuth();
  const state = useAsync(() => getDashboard(), []);

  return (
    <>
      <PageHeader title={`${user?.name}，你好`} description="以下是目前待處理的事項。" />

      <AsyncBlock state={state}>
        {(data) => (
          <>
            {data.admin && (
              <Section title="管理員待辦" description="需要管理員處理的項目，數字為目前筆數。">
                <MetricGrid>
                  <LinkMetric to="/manage/tickets" label="待受理案件" value={data.admin.pending_tickets} tone={data.admin.pending_tickets ? "warn" : undefined} />
                  <LinkMetric to="/manage/tickets" label="已受理未分派" value={data.admin.unassigned_tickets} tone={data.admin.unassigned_tickets ? "warn" : undefined} />
                  <LinkMetric to="/manage/results" label="待檢查維護結果" value={data.admin.pending_results} tone={data.admin.pending_results ? "info" : undefined} />
                  <LinkMetric to="/manage/adoptions" label="待審認養申請" value={data.admin.pending_applications} tone={data.admin.pending_applications ? "info" : undefined} />
                  <LinkMetric to="/manage/care-logs" label="待審維護日誌" value={data.admin.pending_logs} tone={data.admin.pending_logs ? "info" : undefined} />
                  <LinkMetric to="/manage/wishes" label="待審種樹許願" value={data.admin.pending_wishes} tone={data.admin.pending_wishes ? "info" : undefined} />
                  <LinkMetric to="/manage/tickets" label="逾期未完成分派" value={data.admin.overdue_assignments} tone={data.admin.overdue_assignments ? "error" : "ok"} />
                  <Metric label="進行中的認養" value={data.admin.active_adoptions} sub={`有效路樹 ${data.admin.active_trees} 棵`} />
                </MetricGrid>
              </Section>
            )}

            {data.worker && (
              <Section title="我的維護工作">
                <MetricGrid>
                  <LinkMetric to="/my/tasks" label="待處理案件" value={data.worker.open_tasks} tone={data.worker.open_tasks ? "info" : "ok"} />
                  <LinkMetric to="/my/tasks" label="已逾期" value={data.worker.overdue_tasks} tone={data.worker.overdue_tasks ? "error" : "ok"} />
                  <LinkMetric to="/my/tasks" label="需補件" value={data.worker.need_more_results} tone={data.worker.need_more_results ? "warn" : undefined} />
                  <LinkMetric to="/worker/planting" label="待種植許願" value={data.worker.planting_tasks} />
                  <LinkMetric
                    to="/worker/area"
                    label="服務郵遞區號"
                    value={data.worker.area_count}
                    sub={AREA_SOURCE_LABEL[data.worker.area_source]}
                  />
                </MetricGrid>
              </Section>
            )}

            {data.general && (
              <Section title="我的參與">
                <MetricGrid>
                  <LinkMetric to="/my/tickets" label="我的回報" value={data.general.my_tickets} sub={`處理中 ${data.general.my_open_tickets} 件`} />
                  <LinkMetric to="/my/adoptions" label="認養中的樹" value={data.general.my_adoptions} />
                  <LinkMetric
                    to="/my/adoptions"
                    label="累積積分"
                    value={signed(data.general.net_points)}
                    sub="已核准日誌積分 − 違規扣分"
                    tone={data.general.net_points < 0 ? "error" : data.general.net_points > 0 ? "ok" : undefined}
                  />
                  <LinkMetric to="/my/adoptions" label="審核中的日誌" value={data.general.my_pending_logs} />
                  <LinkMetric to="/my/tasks" label="待辦工作" value={data.general.my_tasks} tone={data.general.my_tasks ? "info" : undefined} />
                  <LinkMetric to="/wishes" label="我的許願" value={data.general.my_wishes} />
                </MetricGrid>
              </Section>
            )}

            <Section title="常用功能">
              <div className="quick-grid">
                <QuickCard icon="📣" to="/report" title="回報路樹問題" desc="選擇路樹、填寫問題類型並上傳照片" />
                <QuickCard icon="🔍" to="/trees" title="查詢路樹" desc="依地區、樹種、健康狀態搜尋" />
                <QuickCard icon="🌱" to="/my/adoptions" title="認養與維護日誌" desc="提交日誌、查看積分與違規紀錄" />
                <QuickCard icon="✨" to="/wishes" title="種樹許願" desc="提出希望增設路樹的地點" />
              </div>
            </Section>
          </>
        )}
      </AsyncBlock>
    </>
  );
}

function LinkMetric({
  to,
  label,
  value,
  sub,
  tone,
}: {
  to: string;
  label: string;
  value: number | string;
  sub?: string;
  tone?: "ok" | "warn" | "error" | "info";
}) {
  return (
    <Link to={to} className={`metric${tone ? ` metric-${tone}` : ""}`}>
      <span className="metric-label">{label}</span>
      <span className="metric-value">{value}</span>
      {sub && <span className="metric-sub">{sub}</span>}
    </Link>
  );
}

function QuickCard({ icon, to, title, desc }: { icon: string; to: string; title: string; desc: string }) {
  return (
    <Link className="quick-card" to={to}>
      <span className="quick-icon" aria-hidden="true">
        {icon}
      </span>
      <span>
        <b>{title}</b>
        <span>{desc}</span>
      </span>
    </Link>
  );
}
