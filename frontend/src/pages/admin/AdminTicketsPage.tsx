import { Fragment, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import {
  assignTicket,
  createScheduledTicket,
  listAssignableUsers,
  listTickets,
  resolveTicket,
  reviewTicket,
} from "../../api/endpoints";
import {
  MAINT_RESULT_STATUS_LABEL,
  MAINT_RESULT_STATUS_TONE,
  TICKET_STATUS_LABEL,
  TICKET_STATUS_TONE,
  TICKET_TYPE_LABEL,
  type Ticket,
  type Tree,
} from "../../api/types";
import CancelTicketModal, { CancelRecord } from "../../components/CancelTicketModal";
import TreePicker from "../../components/TreePicker";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  InfoNote,
  Modal,
  Pager,
  PageHeader,
  PhotoGrid,
  Pill,
  Segmented,
  TableWrap,
  Toolbar,
} from "../../components/ui";
import { datePlus, dueText, formatDate, formatDateTime } from "../../lib/format";
import { useAction, useAsync, useDebounced, useTabCounts } from "../../lib/hooks";

const PAGE_SIZE = 12;

type Stage = "pending" | "unassigned" | "in_progress" | "resolved" | "cancelled" | "";
const STAGES: readonly Stage[] = ["pending", "unassigned", "in_progress", "resolved", "cancelled", ""];

/** 審核及分派案件、檢查處理結果、建立定期維護案件（企畫書 1.1.4-1、1.1.4-2、1.1.4-3）。 */
export default function AdminTicketsPage() {
  const [stage, setStage] = useState<Stage>("pending");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [assignTarget, setAssignTarget] = useState<Ticket | null>(null);
  const [scheduledOpen, setScheduledOpen] = useState(false);
  const [cancelTarget, setCancelTarget] = useState<Ticket | null>(null);
  const debouncedSearch = useDebounced(search);
  const action = useAction();

  const state = useAsync(
    () => listTickets({ stage, search: debouncedSearch, page, page_size: PAGE_SIZE }),
    [stage, debouncedSearch, page],
  );

  // 各標籤的件數（套用目前的關鍵字），列表重新載入後一併更新
  const counts = useTabCounts(
    STAGES,
    (s) => listTickets({ stage: s, search: debouncedSearch, page_size: 1 }),
    state.data,
    [debouncedSearch],
  );

  function setStageAndReset(value: Stage) {
    setStage(value);
    setPage(1);
  }

  return (
    <>
      <PageHeader
        title="案件審核與分派"
        description="檢視民眾回報、決定是否受理，並依問題難度、認養狀態與維護人員的服務範圍指派處理人員與完成期限。"
        actions={
          <button className="btn primary" onClick={() => setScheduledOpen(true)}>
            建立定期維護案件
          </button>
        }
      />

      <Toolbar>
        <Segmented<Stage>
          value={stage}
          onChange={setStageAndReset}
          options={[
            { value: "pending", label: "待受理", count: counts.pending },
            { value: "unassigned", label: "待分派", count: counts.unassigned },
            { value: "in_progress", label: "處理中", count: counts.in_progress },
            { value: "resolved", label: "已結案", count: counts.resolved },
            { value: "cancelled", label: "已取消", count: counts.cancelled },
            { value: "", label: "全部", count: counts[""] },
          ]}
        />
        <Field label="關鍵字">
          <input
            type="search"
            value={search}
            placeholder="案件編號、問題類型或地址"
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            style={{ minWidth: 220 }}
          />
        </Field>
      </Toolbar>

      {action.error && <ErrorNote message={action.error} />}

      <AsyncBlock state={state} empty={<EmptyState title="沒有符合條件的案件" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的案件" hint="切換上方的狀態分頁可以看到其他階段的案件。" />
          ) : (
            <>
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>案件</th>
                      <th>路樹</th>
                      <th>回報人</th>
                      <th>提出時間</th>
                      <th>狀態</th>
                      <th>處理情形</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((ticket) => (
                      <TicketRow
                        key={ticket.ticket_id}
                        ticket={ticket}
                        busy={action.busy}
                        onAssign={() => setAssignTarget(ticket)}
                        onCancel={() => setCancelTarget(ticket)}
                        onReview={(accept) =>
                          action
                            .run(() => reviewTicket(ticket.ticket_id, { action: accept ? "accept" : "reject" }))
                            .then((ok) => ok && state.reload())
                        }
                        onResolve={() =>
                          action.run(() => resolveTicket(ticket.ticket_id)).then((ok) => ok && state.reload())
                        }
                      />
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>

      {assignTarget && (
        <AssignModal
          ticket={assignTarget}
          onClose={() => setAssignTarget(null)}
          onDone={() => {
            setAssignTarget(null);
            state.reload();
          }}
        />
      )}

      {cancelTarget && (
        <CancelTicketModal
          ticket={cancelTarget}
          onClose={() => setCancelTarget(null)}
          onDone={() => {
            setCancelTarget(null);
            state.reload();
          }}
        />
      )}

      {scheduledOpen && (
        <ScheduledModal
          onClose={() => setScheduledOpen(false)}
          onDone={() => {
            setScheduledOpen(false);
            state.reload();
          }}
        />
      )}
    </>
  );
}

function TicketRow({
  ticket,
  busy,
  onAssign,
  onCancel,
  onReview,
  onResolve,
}: {
  ticket: Ticket;
  busy: boolean;
  onAssign: () => void;
  onCancel: () => void;
  onReview: (accept: boolean) => void;
  onResolve: () => void;
}) {
  const [open, setOpen] = useState(false);
  const latestAssignment = ticket.assignments[0];
  const latestResult = latestAssignment?.results[0];
  const canAssign = ticket.status === "accepted" && ticket.resolved_at === null;
  const canResolve = ticket.resolved_at === null && latestResult?.status === "approved";
  const overdue = canAssign && latestAssignment && latestResult?.status !== "approved" && dueText(latestAssignment.due_date).startsWith("逾期");

  return (
    <Fragment>
      <tr>
        <td>
          <strong>#{ticket.ticket_id}</strong>
          <span className="sub">
            {ticket.issue_type}
            {ticket.ticket_type === "scheduled" && ` · ${TICKET_TYPE_LABEL.scheduled}`}
          </span>
        </td>
        <td className="wrap">
          <Link to={`/trees/${ticket.tree_id}`}>#{ticket.tree_id}</Link>
          <span className="sub">
            {ticket.tree_address} · {ticket.tree_zipcode}
          </span>
        </td>
        <td className="small">{ticket.reporter_name ?? <span className="muted">匿名 / 系統</span>}</td>
        <td className="nowrap small">{formatDate(ticket.created_at)}</td>
        <td>
          <Pill tone={TICKET_STATUS_TONE[ticket.status]}>{TICKET_STATUS_LABEL[ticket.status]}</Pill>
          {ticket.resolved_at && (
            <>
              {" "}
              <Pill tone="ok">已結案</Pill>
            </>
          )}
        </td>
        <td className="small">
          {latestAssignment ? (
            <>
              {latestAssignment.assignee_name}
              <span className="sub">
                期限 {formatDate(latestAssignment.due_date)}
                {overdue && <span className="error">（{dueText(latestAssignment.due_date)}）</span>}
              </span>
              {latestResult && (
                <Pill tone={MAINT_RESULT_STATUS_TONE[latestResult.status]}>
                  {MAINT_RESULT_STATUS_LABEL[latestResult.status]}
                </Pill>
              )}
            </>
          ) : (
            <span className="muted">未分派</span>
          )}
        </td>
        <td className="actions">
          <div>
            {ticket.status === "submitted" && (
              <>
                <button className="btn small primary" disabled={busy} onClick={() => onReview(true)}>
                  受理
                </button>
                <button className="btn small danger" disabled={busy} onClick={() => onReview(false)}>
                  不受理
                </button>
              </>
            )}
            {canAssign && (
              <button className="btn small" disabled={busy} onClick={onAssign}>
                {latestAssignment ? "重新分派" : "分派"}
              </button>
            )}
            {canResolve && (
              <button className="btn small primary" disabled={busy} onClick={onResolve}>
                結案
              </button>
            )}
            {ticket.can_cancel && (
              <button className="btn small danger ghost" disabled={busy} onClick={onCancel}>
                取消案件
              </button>
            )}
            <button className="btn small ghost" onClick={() => setOpen((v) => !v)}>
              {open ? "收合" : "詳細"}
            </button>
          </div>
        </td>
      </tr>

      {open && (
        <tr className="detail-row">
          <td colSpan={7}>
            {ticket.description && <p className="small">{ticket.description}</p>}
            <PhotoGrid photos={ticket.photos} label="回報照片" />
            <CancelRecord ticket={ticket} />
            {ticket.accepted_at && (
              <p className="muted small" style={{ marginTop: 8 }}>
                受理：{ticket.accepted_by_name} · {formatDateTime(ticket.accepted_at)}
              </p>
            )}
            {ticket.assignments.length > 0 && (
              <ul className="timeline" style={{ marginTop: 12 }}>
                {ticket.assignments.map((assignment) => (
                  <li
                    key={assignment.assignment_id}
                    className={assignment.results.some((r) => r.status === "approved") ? "done" : "active"}
                  >
                    <div className="timeline-head">
                      分派給 {assignment.assignee_name}
                      <span className="timeline-time">
                        {formatDateTime(assignment.assigned_at)} · 期限 {formatDate(assignment.due_date)}
                      </span>
                    </div>
                    {assignment.results.length === 0 ? (
                      <div className="timeline-body muted small">尚未回報處理結果</div>
                    ) : (
                      assignment.results.map((result) => (
                        <div className="timeline-body" key={result.result_id}>
                          <div className="inline">
                            <span className="small">{formatDate(result.work_date)}</span>
                            <Pill tone={MAINT_RESULT_STATUS_TONE[result.status]}>
                              {MAINT_RESULT_STATUS_LABEL[result.status]}
                            </Pill>
                          </div>
                          <div className="small">{result.content}</div>
                          {result.review_comment && <div className="muted small">檢查意見：{result.review_comment}</div>}
                          <PhotoGrid photos={result.photos} label="處理照片" />
                        </div>
                      ))
                    )}
                  </li>
                ))}
              </ul>
            )}
          </td>
        </tr>
      )}
    </Fragment>
  );
}

/** 分派：認養人優先，其餘列出服務範圍涵蓋該郵遞區號的維護人員。 */
function AssignModal({ ticket, onClose, onDone }: { ticket: Ticket; onClose: () => void; onDone: () => void }) {
  const candidates = useAsync(() => listAssignableUsers(ticket.ticket_id), [ticket.ticket_id]);
  const [assigneeId, setAssigneeId] = useState<number | null>(null);
  const [dueDate, setDueDate] = useState(datePlus(7));
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (assigneeId === null) {
      action.setError("請選擇處理人員");
      return;
    }
    const ok = await action.run(() => assignTicket(ticket.ticket_id, { assignee_id: assigneeId, due_date: dueDate }));
    if (ok) onDone();
  }

  return (
    <Modal title={`分派案件 #${ticket.ticket_id}`} onClose={onClose} width={620}>
      <p className="muted small" style={{ marginBottom: 14 }}>
        {ticket.issue_type} · 路樹 #{ticket.tree_id} {ticket.tree_address}（{ticket.tree_zipcode}）
      </p>

      <AsyncBlock state={candidates}>
        {(data) => (
          <form className="form" onSubmit={onSubmit}>
            {data.adopter && (
              <>
                <InfoNote>
                  這棵樹目前由 {data.adopter.name} 認養。依企畫書的處理原則，已有認養人的樹木優先交由認養人處理；
                  需要較高專業能力的工作再另行安排維護人員。
                </InfoNote>
                <label className={`check-card${assigneeId === data.adopter.user_id ? " on" : ""}`}>
                  <input
                    type="radio"
                    name="assignee"
                    checked={assigneeId === data.adopter.user_id}
                    onChange={() => setAssigneeId(data.adopter!.user_id)}
                  />
                  <span>
                    <strong>{data.adopter.name}</strong>
                    <span className="muted small" style={{ display: "block" }}>
                      認養人 · {data.adopter.email}
                    </span>
                  </span>
                </label>
              </>
            )}

            <Field label="維護人員" hint={`服務範圍涵蓋 ${ticket.tree_zipcode} 的人員；括號內為目前未完成的分派數。`}>
              {data.workers.length === 0 ? (
                <p className="muted small">沒有服務範圍涵蓋這個郵遞區號的維護人員，請先到「人員範圍」調整。</p>
              ) : (
                <div className="check-grid">
                  {data.workers.map((worker) => (
                    <label key={worker.user_id} className={`check-card${assigneeId === worker.user_id ? " on" : ""}`}>
                      <input
                        type="radio"
                        name="assignee"
                        checked={assigneeId === worker.user_id}
                        onChange={() => setAssigneeId(worker.user_id)}
                      />
                      <span>
                        <strong>{worker.name}</strong>
                        <span className="muted small" style={{ display: "block" }}>
                          {worker.employment_type === "staff" ? "正式" : "額外聘請"} · 手上 {worker.open_assignments} 件
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
              )}
            </Field>

            <Field label="完成期限" required>
              <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} required />
            </Field>
            <div className="btn-row" style={{ marginTop: -8 }}>
              {[3, 7, 14, 30].map((days) => (
                <button key={days} type="button" className="btn small" onClick={() => setDueDate(datePlus(days))}>
                  {days} 天後
                </button>
              ))}
            </div>

            {action.error && <ErrorNote message={action.error} />}

            <div className="btn-row">
              <button className="btn primary" disabled={action.busy}>
                {action.busy ? "送出中…" : "確認分派"}
              </button>
              <button type="button" className="btn" onClick={onClose}>
                取消
              </button>
            </div>
          </form>
        )}
      </AsyncBlock>
    </Modal>
  );
}

/** 建立定期維護案件：僅適用於沒有認養人的路樹，案件類型標為 scheduled。 */
function ScheduledModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [tree, setTree] = useState<Tree | null>(null);
  const [issueType, setIssueType] = useState("定期修剪");
  const [description, setDescription] = useState("");
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!tree) {
      action.setError("請選擇路樹");
      return;
    }
    const ok = await action.run(() =>
      createScheduledTicket({ tree_id: tree.tree_id, issue_type: issueType, description }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title="建立定期維護案件" onClose={onClose}>
      <InfoNote>
        定期維護案件適用於沒有認養人的路樹，沒有回報人、建立後直接進入「已受理」，可立即分派給維護人員。
      </InfoNote>

      <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
        <Field label="路樹" required>
          <TreePicker value={tree} onChange={setTree} filter={{ is_active: true }} />
        </Field>

        <Field label="維護項目" required>
          <input type="text" value={issueType} maxLength={30} onChange={(e) => setIssueType(e.target.value)} required />
        </Field>

        <Field label="說明">
          <textarea value={description} rows={3} onChange={(e) => setDescription(e.target.value)} />
        </Field>

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "建立中…" : "建立案件"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
