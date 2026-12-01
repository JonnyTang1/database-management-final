import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { applyAdoption, getTree } from "../../api/endpoints";
import {
  ADOPTION_END_REASON_LABEL,
  ROOT_AGGRESSIVENESS_LABEL,
  TICKET_STATUS_LABEL,
  TICKET_STATUS_TONE,
  TICKET_TYPE_LABEL,
  TREE_HEALTH_LABEL,
  TREE_HEALTH_TONE,
  TREE_STATUS_LABEL,
  TREE_STATUS_TONE,
  type Ticket,
} from "../../api/types";
import { useAuth } from "../../auth";
import {
  AsyncBlock,
  DetailList,
  EmptyState,
  ErrorNote,
  Panel,
  PageHeader,
  PhotoGrid,
  Pill,
  Section,
  SuccessNote,
  TreeFlags,
} from "../../components/ui";
import { formatCoord, formatDate, formatDateTime } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";
import CancelTicketModal, { CancelRecord } from "../../components/CancelTicketModal";
import ReportTicketModal from "../../components/ReportTicketModal";

export default function TreeDetailPage() {
  const { treeId } = useParams();
  const id = Number(treeId);
  const { user } = useAuth();
  const state = useAsync(() => getTree(id), [id]);
  const apply = useAction();
  const [reporting, setReporting] = useState(false);

  return (
    <AsyncBlock state={state}>
      {(tree) => (
        <>
          <PageHeader
            title={`路樹 #${tree.tree_id}`}
            description={
              <>
                {tree.address} · {tree.zipcode} {tree.borough}
              </>
            }
            actions={
              <>
                <Link className="btn" to="/trees">
                  回到列表
                </Link>
                {tree.is_active && (
                  <button className="btn" onClick={() => setReporting(true)}>
                    回報問題
                  </button>
                )}
                {user?.role === "general" && tree.is_active && tree.adoption_open && !tree.is_adopted && tree.status === "Alive" && (
                  <button
                    className="btn primary"
                    disabled={apply.busy}
                    onClick={() =>
                      apply
                        .run(() => applyAdoption({ tree_id: tree.tree_id }), "認養申請已送出，請等待管理員審核。")
                        .then(() => state.reload())
                    }
                  >
                    {apply.busy ? "送出中…" : "申請認養"}
                  </button>
                )}
              </>
            }
          />

          {apply.error && <ErrorNote message={apply.error} />}
          {apply.done && <SuccessNote message={apply.done} />}
          {!tree.is_active && (
            <div className="note note-warn">
              這棵路樹已於 {formatDateTime(tree.removed_at)} 標示為停用（軟刪除），歷史案件與認養紀錄仍保留。
            </div>
          )}

          <div className="split">
            <div>
              <Section title="案件紀錄" description={`共 ${tree.tickets.length} 筆問題回報與定期維護`}>
                {tree.tickets.length === 0 ? (
                  <EmptyState title="這棵樹目前沒有案件紀錄" />
                ) : (
                  <div className="stack">
                    {tree.tickets.map((ticket) => (
                      <TicketCard key={ticket.ticket_id} ticket={ticket} onChanged={state.reload} />
                    ))}
                  </div>
                )}
              </Section>
            </div>

            <div className="sticky stack">
              <Panel>
                <h2>基本資料</h2>
                <DetailList
                  items={[
                    { label: "樹種", value: tree.spc_common ?? "未登錄" },
                    {
                      label: "狀態",
                      value: <Pill tone={TREE_STATUS_TONE[tree.status]}>{TREE_STATUS_LABEL[tree.status]}</Pill>,
                    },
                    {
                      label: "健康程度",
                      value: tree.health ? (
                        <Pill tone={TREE_HEALTH_TONE[tree.health]}>{TREE_HEALTH_LABEL[tree.health]}</Pill>
                      ) : (
                        "—"
                      ),
                    },
                    { label: "座標", value: <span className="num">{formatCoord(tree.latitude, tree.longitude)}</span> },
                    { label: "問題旗標", value: <TreeFlags tree={tree} /> },
                    {
                      label: "認養狀態",
                      value: tree.is_adopted ? (
                        <Pill tone="ok">{tree.adopter_name} 認養中</Pill>
                      ) : tree.adoption_open ? (
                        <Pill tone="info">開放申請</Pill>
                      ) : (
                        <Pill>未開放</Pill>
                      ),
                    },
                  ]}
                />
              </Panel>

              {tree.species && (
                <Panel>
                  <h2>樹種特性</h2>
                  <DetailList
                    items={[
                      { label: "常用名稱", value: tree.species.spc_common },
                      { label: "成樹高度", value: tree.species.mature_height ? `${tree.species.mature_height} 公尺` : "—" },
                      {
                        label: "根系侵略性",
                        value: tree.species.root_aggressiveness
                          ? ROOT_AGGRESSIVENESS_LABEL[tree.species.root_aggressiveness]
                          : "—",
                      },
                      { label: "可種於電線下", value: tree.species.near_wire_ok ? "是" : "否" },
                    ]}
                  />
                </Panel>
              )}

              <Panel>
                <h2>認養紀錄</h2>
                {tree.adoptions.length === 0 ? (
                  <p className="muted small">尚無認養紀錄。</p>
                ) : (
                  <ul className="timeline" style={{ marginTop: 10 }}>
                    {tree.adoptions.map((adoption) => (
                      <li key={adoption.application_id} className={adoption.released_at ? "done" : "active"}>
                        <div className="timeline-head">
                          {adoption.user_name}
                          <span className="timeline-time">
                            {formatDate(adoption.adopted_at)} ～ {adoption.released_at ? formatDate(adoption.released_at) : "認養中"}
                          </span>
                        </div>
                        <div className="timeline-body small">
                          日誌 {adoption.log_count} 篇 · 積分 {adoption.net_points}
                          {adoption.end_reason && ` · 結束原因：${ADOPTION_END_REASON_LABEL[adoption.end_reason]}`}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            </div>
          </div>

          {reporting && (
            <ReportTicketModal
              tree={tree}
              // 關閉後才重新載入，避免載入中把對話框（成功訊息）一起卸載
              onClose={() => {
                setReporting(false);
                state.reload();
              }}
            />
          )}
        </>
      )}
    </AsyncBlock>
  );
}

/** 單一案件卡片：基本資訊 + 分派與維護結果的處理歷程。 */
function TicketCard({ ticket, onChanged }: { ticket: Ticket; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const hasDetail = ticket.assignments.length > 0 || ticket.photos.length > 0;

  return (
    <Panel>
      <div className="inline" style={{ justifyContent: "space-between" }}>
        <div className="inline">
          <strong>#{ticket.ticket_id}</strong>
          <span>{ticket.issue_type}</span>
          <Pill tone={TICKET_STATUS_TONE[ticket.status]}>{TICKET_STATUS_LABEL[ticket.status]}</Pill>
          {ticket.resolved_at && <Pill tone="ok">已完成</Pill>}
          {ticket.ticket_type === "scheduled" && <Pill>{TICKET_TYPE_LABEL.scheduled}</Pill>}
        </div>
        <span className="inline">
          {ticket.can_cancel && (
            <button className="btn small danger ghost" onClick={() => setCancelling(true)}>
              取消案件
            </button>
          )}
          <span className="muted small">{formatDateTime(ticket.created_at)}</span>
        </span>
      </div>

      {ticket.description && <p className="small" style={{ marginTop: 8 }}>{ticket.description}</p>}
      <CancelRecord ticket={ticket} />
      {cancelling && (
        <CancelTicketModal
          ticket={ticket}
          onClose={() => setCancelling(false)}
          onDone={() => {
            setCancelling(false);
            onChanged();
          }}
        />
      )}

      <p className="muted small" style={{ marginTop: 6 }}>
        回報人：{ticket.reporter_name ?? (ticket.ticket_type === "scheduled" ? "系統建立" : "匿名")}
      </p>

      {hasDetail && (
        <button className="btn small ghost" style={{ marginTop: 8 }} onClick={() => setOpen((v) => !v)}>
          {open ? "收合處理歷程" : "查看處理歷程"}
        </button>
      )}

      {open && (
        <div style={{ marginTop: 12 }}>
          <PhotoGrid photos={ticket.photos} label="回報照片" />
          {ticket.assignments.length > 0 && (
            <ul className="timeline" style={{ marginTop: 12 }}>
              {ticket.assignments.map((assignment) => (
                <li key={assignment.assignment_id} className={assignment.results.some((r) => r.status === "approved") ? "done" : "active"}>
                  <div className="timeline-head">
                    分派給 {assignment.assignee_name}
                    <span className="timeline-time">
                      {formatDateTime(assignment.assigned_at)} · 期限 {formatDate(assignment.due_date)}
                    </span>
                  </div>
                  {assignment.results.map((result) => (
                    <div className="timeline-body" key={result.result_id}>
                      <div>
                        {formatDate(result.work_date)}：{result.content}
                      </div>
                      {result.review_comment && <div className="muted small">檢查意見：{result.review_comment}</div>}
                      <PhotoGrid photos={result.photos} label="處理照片" />
                    </div>
                  ))}
                  {assignment.results.length === 0 && <div className="timeline-body muted small">尚未回報處理結果</div>}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}
