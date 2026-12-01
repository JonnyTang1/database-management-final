import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { listTickets } from "../../api/endpoints";
import {
  MAINT_RESULT_STATUS_LABEL,
  MAINT_RESULT_STATUS_TONE,
  TICKET_STATUS_LABEL,
  TICKET_STATUS_TONE,
  TICKET_TYPE_LABEL,
  type Ticket,
} from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  Pager,
  PageHeader,
  PhotoGrid,
  Pill,
  Segmented,
  TableWrap,
  Toolbar,
} from "../../components/ui";
import { formatDate, formatDateTime } from "../../lib/format";
import { useAsync } from "../../lib/hooks";
import CancelTicketModal, { CancelRecord } from "../../components/CancelTicketModal";

const PAGE_SIZE = 10;

type Filter = "" | "submitted" | "accepted" | "rejected" | "cancelled";

/** 查詢自己具名提出的案件與處理進度（企畫書 1.1.2-2）。 */
export default function MyTicketsPage() {
  const [filter, setFilter] = useState<Filter>("");
  const [page, setPage] = useState(1);
  const state = useAsync(
    () => listTickets({ mine: true, status: filter, page, page_size: PAGE_SIZE }),
    [filter, page],
  );

  return (
    <>
      <PageHeader
        title="我的案件"
        description="這裡只會顯示具名提出的回報。匿名回報不會記錄回報人，因此無法查詢進度。"
        actions={
          <Link className="btn primary" to="/trees">
            到路樹查詢回報問題
          </Link>
        }
      />

      <Toolbar>
        <Segmented<Filter>
          value={filter}
          onChange={(value) => {
            setFilter(value);
            setPage(1);
          }}
          options={[
            { value: "", label: "全部" },
            { value: "submitted", label: "待受理" },
            { value: "accepted", label: "已受理" },
            { value: "rejected", label: "不受理" },
            { value: "cancelled", label: "已取消" },
          ]}
        />
      </Toolbar>

      <AsyncBlock
        state={state}
        empty={
          <EmptyState
            title="還沒有具名提出的案件"
            hint="發現路樹有問題時，在「路樹查詢」的地圖上點選該路樹即可回報。"
            action={
              <Link className="btn primary" to="/trees">
                到路樹查詢回報問題
              </Link>
            }
          />
        }
      >
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的案件" />
          ) : (
            <>
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>案件</th>
                      <th>路樹</th>
                      <th>提出時間</th>
                      <th>狀態</th>
                      <th>目前進度</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((ticket) => (
                      <TicketRow key={ticket.ticket_id} ticket={ticket} onChanged={state.reload} />
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>
    </>
  );
}

function TicketRow({ ticket, onChanged }: { ticket: Ticket; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const latestAssignment = ticket.assignments[0];
  const latestResult = latestAssignment?.results[0];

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
          <span className="sub">{ticket.tree_address}</span>
        </td>
        <td className="nowrap">{formatDate(ticket.created_at)}</td>
        <td>
          <Pill tone={TICKET_STATUS_TONE[ticket.status]}>{TICKET_STATUS_LABEL[ticket.status]}</Pill>
        </td>
        <td>
          {ticket.resolved_at ? (
            <Pill tone="ok">已完成</Pill>
          ) : ticket.status === "rejected" ? (
            <span className="muted small">不受理</span>
          ) : ticket.status === "cancelled" ? (
            <span className="muted small">已於 {formatDate(ticket.cancelled_at)} 取消</span>
          ) : latestResult ? (
            <Pill tone={MAINT_RESULT_STATUS_TONE[latestResult.status]}>
              {MAINT_RESULT_STATUS_LABEL[latestResult.status]}
            </Pill>
          ) : latestAssignment ? (
            <span className="small">已派工，期限 {formatDate(latestAssignment.due_date)}</span>
          ) : ticket.status === "accepted" ? (
            <span className="muted small">已受理，等待派工</span>
          ) : (
            <span className="muted small">等待管理員受理</span>
          )}
        </td>
        <td className="actions">
          <div>
            <button className="btn small ghost" onClick={() => setOpen((v) => !v)}>
              {open ? "收合" : "詳細"}
            </button>
            {ticket.can_cancel && (
              <button className="btn small danger" onClick={() => setCancelling(true)}>
                取消案件
              </button>
            )}
          </div>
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
        </td>
      </tr>

      {open && (
        <tr className="detail-row">
          <td colSpan={6}>
            {ticket.description && <p className="small">{ticket.description}</p>}
            <PhotoGrid photos={ticket.photos} label="回報照片" />
            <CancelRecord ticket={ticket} />

            {ticket.assignments.length === 0 ? (
              <p className="muted small" style={{ marginTop: 10 }}>
                尚未指派處理人員。
              </p>
            ) : (
              <ul className="timeline" style={{ marginTop: 12 }}>
                <li className="done">
                  <div className="timeline-head">
                    提出回報<span className="timeline-time">{formatDateTime(ticket.created_at)}</span>
                  </div>
                </li>
                {ticket.accepted_at && (
                  <li className="done">
                    <div className="timeline-head">
                      管理員受理<span className="timeline-time">{formatDateTime(ticket.accepted_at)}</span>
                    </div>
                  </li>
                )}
                {ticket.assignments.map((assignment) => (
                  <li
                    key={assignment.assignment_id}
                    className={assignment.results.some((r) => r.status === "approved") ? "done" : "active"}
                  >
                    <div className="timeline-head">
                      指派處理
                      <span className="timeline-time">完成期限 {formatDate(assignment.due_date)}</span>
                    </div>
                    {assignment.results.length === 0 ? (
                      <div className="timeline-body muted small">處理中，尚未回報結果</div>
                    ) : (
                      assignment.results.map((result) => (
                        <div className="timeline-body" key={result.result_id}>
                          <div className="inline">
                            <span className="small">{formatDate(result.work_date)} 完成</span>
                            <Pill tone={MAINT_RESULT_STATUS_TONE[result.status]}>
                              {MAINT_RESULT_STATUS_LABEL[result.status]}
                            </Pill>
                          </div>
                          <div className="small">{result.content}</div>
                          <PhotoGrid photos={result.photos} label="處理照片" />
                        </div>
                      ))
                    )}
                  </li>
                ))}
                {ticket.resolved_at && (
                  <li className="done">
                    <div className="timeline-head">
                      管理員確認完成<span className="timeline-time">{formatDateTime(ticket.resolved_at)}</span>
                    </div>
                  </li>
                )}
              </ul>
            )}
          </td>
        </tr>
      )}
    </Fragment>
  );
}
