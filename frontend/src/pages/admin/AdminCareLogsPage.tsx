import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { createViolation, listAdoptions, listCareLogs, listViolations, reviewCareLog } from "../../api/endpoints";
import { CARE_LOG_STATUS_LABEL, CARE_LOG_STATUS_TONE, type CareLog, type CareLogStatus } from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  InfoNote,
  Modal,
  Pager,
  Panel,
  PageHeader,
  PhotoGrid,
  Pill,
  Section,
  Segmented,
  TableWrap,
  Toolbar,
} from "../../components/ui";
import { formatDate, formatDateTime } from "../../lib/format";
import { useAction, useAsync, useTabCounts } from "../../lib/hooks";

const PAGE_SIZE = 10;
/** 預設給分級距，審核時可自行調整。 */
const POINT_PRESETS = [5, 10, 15, 20];

type Filter = CareLogStatus | "";
const FILTERS: readonly Filter[] = ["submitted", "approved", "rejected", ""];

/** 審核維護日誌及管理積分（企畫書 1.1.4-5）。 */
export default function AdminCareLogsPage() {
  const [filter, setFilter] = useState<Filter>("submitted");
  const [page, setPage] = useState(1);
  const [target, setTarget] = useState<CareLog | null>(null);
  const [violationOpen, setViolationOpen] = useState(false);

  const logs = useAsync(() => listCareLogs({ status: filter, page, page_size: PAGE_SIZE }), [filter, page]);
  // 各標籤的件數，列表重新載入後一併更新
  const counts = useTabCounts(FILTERS, (f) => listCareLogs({ status: f, page_size: 1 }), logs.data);
  const violations = useAsync(() => listViolations(), []);

  return (
    <>
      <PageHeader
        title="維護日誌與積分"
        description="檢查日誌是否記錄了應執行的維護工作，依審核結果給予積分；長期未提交或疏於維護可記錄違規並扣分。"
        actions={
          <button className="btn" onClick={() => setViolationOpen(true)}>
            記錄違規
          </button>
        }
      />

      <Section title="維護日誌">
        <Toolbar>
          <Segmented<Filter>
            value={filter}
            onChange={(value) => {
              setFilter(value);
              setPage(1);
            }}
            options={[
              { value: "submitted", label: "待審核", count: counts.submitted },
              { value: "approved", label: "已通過", count: counts.approved },
              { value: "rejected", label: "已駁回", count: counts.rejected },
              { value: "", label: "全部", count: counts[""] },
            ]}
          />
        </Toolbar>

        <AsyncBlock state={logs} empty={<EmptyState title="目前沒有待審核的維護日誌" />}>
          {(data) =>
            data.results.length === 0 ? (
              <EmptyState title="沒有符合條件的日誌" />
            ) : (
              <>
                <div className="stack">
                  {data.results.map((log) => (
                    <Panel key={log.log_id}>
                      <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                        <div>
                          <div className="inline">
                            <strong>日誌 #{log.log_id}</strong>
                            <Pill tone={CARE_LOG_STATUS_TONE[log.status]}>{CARE_LOG_STATUS_LABEL[log.status]}</Pill>
                            {log.status === "approved" && <Pill tone="ok">+{log.points_earned} 分</Pill>}
                          </div>
                          <p className="muted small" style={{ marginTop: 4 }}>
                            {log.user_name} · <Link to={`/trees/${log.tree_id}`}>#{log.tree_id}</Link> {log.tree_address}
                          </p>
                        </div>
                        {log.status === "submitted" && (
                          <button className="btn primary small" onClick={() => setTarget(log)}>
                            審核
                          </button>
                        )}
                      </div>

                      <p className="small" style={{ marginTop: 12 }}>
                        <span className="muted">{formatDate(log.work_date)}：</span>
                        {log.content}
                      </p>
                      {log.note && <p className="muted small">備註：{log.note}</p>}
                      <PhotoGrid photos={log.photos} />

                      <p className="muted small" style={{ marginTop: 8 }}>
                        提交時間 {formatDateTime(log.submitted_at)}
                        {log.reviewed_at && ` · ${formatDate(log.reviewed_at)} 由 ${log.reviewed_by_name} 審核`}
                      </p>
                    </Panel>
                  ))}
                </div>
                <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
              </>
            )
          }
        </AsyncBlock>
      </Section>

      <Section title="違規紀錄" description="扣分會直接反映在認養人的累積積分上。">
        <AsyncBlock state={violations} empty={<EmptyState title="目前沒有違規紀錄" />}>
          {(data) =>
            data.length === 0 ? (
              <EmptyState title="目前沒有違規紀錄" />
            ) : (
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>時間</th>
                      <th>認養人</th>
                      <th>路樹</th>
                      <th className="wrap">原因</th>
                      <th>關聯案件</th>
                      <th className="num">扣分</th>
                      <th>記錄者</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.map((v) => (
                      <tr key={v.violation_id}>
                        <td className="nowrap small">{formatDate(v.recorded_at)}</td>
                        <td>{v.user_name}</td>
                        <td className="wrap">
                          <Link to={`/trees/${v.tree_id}`}>#{v.tree_id}</Link>
                          <span className="sub">{v.tree_address}</span>
                        </td>
                        <td className="wrap">{v.reason}</td>
                        <td className="num small">{v.ticket_id ? `#${v.ticket_id}` : "—"}</td>
                        <td className="num error">−{v.points_deducted}</td>
                        <td className="small">{v.recorded_by_name}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )
          }
        </AsyncBlock>
      </Section>

      {target && (
        <ReviewModal
          log={target}
          onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            logs.reload();
          }}
        />
      )}

      {violationOpen && (
        <ViolationModal
          onClose={() => setViolationOpen(false)}
          onDone={() => {
            setViolationOpen(false);
            violations.reload();
          }}
        />
      )}
    </>
  );
}

function ReviewModal({ log, onClose, onDone }: { log: CareLog; onClose: () => void; onDone: () => void }) {
  const [decision, setDecision] = useState<"approved" | "rejected">("approved");
  const [points, setPoints] = useState(10);
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      reviewCareLog(log.log_id, { status: decision, points_earned: decision === "approved" ? points : 0 }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={`審核維護日誌 #${log.log_id}`} onClose={onClose}>
      <p className="small">
        {log.user_name} · 路樹 #{log.tree_id} {log.tree_address}
      </p>
      <p className="small" style={{ marginTop: 8 }}>
        <span className="muted">{formatDate(log.work_date)}：</span>
        {log.content}
      </p>
      {log.note && <p className="muted small">備註：{log.note}</p>}
      <PhotoGrid photos={log.photos} />

      <form className="form" style={{ marginTop: 16 }} onSubmit={onSubmit}>
        <Field label="審核結果" required>
          <div className="check-grid">
            <label className={`check-card${decision === "approved" ? " on" : ""}`}>
              <input type="radio" checked={decision === "approved"} onChange={() => setDecision("approved")} />
              <span>
                <strong>通過</strong>
                <span className="muted small" style={{ display: "block" }}>
                  給予積分
                </span>
              </span>
            </label>
            <label className={`check-card${decision === "rejected" ? " on" : ""}`}>
              <input type="radio" checked={decision === "rejected"} onChange={() => setDecision("rejected")} />
              <span>
                <strong>駁回</strong>
                <span className="muted small" style={{ display: "block" }}>
                  不計分
                </span>
              </span>
            </label>
          </div>
        </Field>

        {decision === "approved" ? (
          <>
            <Field label="給予積分" required hint="依工作內容給分，不由審核狀態唯一決定（企畫書 2.4.2）。">
              <input
                type="number"
                min={0}
                value={points}
                onChange={(e) => setPoints(Number(e.target.value))}
                required
              />
            </Field>
            <div className="btn-row" style={{ marginTop: -8 }}>
              {POINT_PRESETS.map((p) => (
                <button key={p} type="button" className={`btn small${points === p ? " primary" : ""}`} onClick={() => setPoints(p)}>
                  {p} 分
                </button>
              ))}
            </div>
          </>
        ) : (
          <InfoNote>駁回的日誌積分固定為 0。若認養人長期未確實維護，可另外以「記錄違規」扣分。</InfoNote>
        )}

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "送出中…" : "送出審核結果"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ViolationModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const adoptions = useAsync(() => listAdoptions({ current: true }), []);
  const [applicationId, setApplicationId] = useState("");
  const [reason, setReason] = useState("");
  const [points, setPoints] = useState(10);
  const [ticketId, setTicketId] = useState("");
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      createViolation({
        application_id: Number(applicationId),
        ticket_id: ticketId ? Number(ticketId) : null,
        reason,
        points_deducted: points,
      }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title="記錄違規" onClose={onClose}>
      <InfoNote>
        適用於認養人未依規定提交日誌，或因疏於維護導致樹木發生問題。違規會扣除積分，累積過多時可在「停權管理」終止認養資格。
      </InfoNote>

      <AsyncBlock state={adoptions}>
        {(list) => (
          <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
            <Field label="認養關係" required>
              <select value={applicationId} onChange={(e) => setApplicationId(e.target.value)} required>
                <option value="">請選擇</option>
                {list.map((a) => (
                  <option key={a.application_id} value={a.application_id}>
                    {a.user_name} — 路樹 #{a.tree_id} {a.tree_address}（積分 {a.net_points}）
                  </option>
                ))}
              </select>
            </Field>

            <Field label="違規原因" required>
              <textarea
                value={reason}
                rows={3}
                placeholder="例如：連續兩期未提交維護日誌。"
                onChange={(e) => setReason(e.target.value)}
                required
              />
            </Field>

            <div className="field-row">
              <Field label="扣除積分" required>
                <input type="number" min={1} value={points} onChange={(e) => setPoints(Number(e.target.value))} required />
              </Field>
              <Field label="關聯案件編號" hint="因疏於維護造成的問題案件；未提交日誌可留空。">
                <input type="number" value={ticketId} placeholder="選填" onChange={(e) => setTicketId(e.target.value)} />
              </Field>
            </div>

            {action.error && <ErrorNote message={action.error} />}

            <div className="btn-row">
              <button className="btn primary" disabled={action.busy}>
                {action.busy ? "送出中…" : "記錄違規"}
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
