import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { listMaintResults, reviewMaintResult } from "../../api/endpoints";
import {
  MAINT_RESULT_STATUS_LABEL,
  MAINT_RESULT_STATUS_TONE,
  type MaintResultReviewItem,
  type MaintResultStatus,
} from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  Modal,
  Pager,
  Panel,
  PageHeader,
  PhotoGrid,
  Pill,
  Segmented,
  Toolbar,
} from "../../components/ui";
import { dueText, formatDate, formatDateTime } from "../../lib/format";
import { useAction, useAsync, useTabCounts } from "../../lib/hooks";

const PAGE_SIZE = 10;

type Filter = MaintResultStatus | "";
const FILTERS: readonly Filter[] = ["pending", "need_more", "approved", ""];

/** 檢查案件處理結果（企畫書 1.1.4-2）。 */
export default function AdminResultsPage() {
  const [filter, setFilter] = useState<Filter>("pending");
  const [page, setPage] = useState(1);
  const [target, setTarget] = useState<MaintResultReviewItem | null>(null);
  const state = useAsync(() => listMaintResults({ status: filter, page, page_size: PAGE_SIZE }), [filter, page]);
  // 各標籤的件數，列表重新載入後一併更新
  const counts = useTabCounts(FILTERS, (f) => listMaintResults({ status: f, page_size: 1 }), state.data);

  return (
    <>
      <PageHeader
        title="維護結果檢查"
        description="檢查處理人員上傳的說明與照片。資料不足以確認問題已解決時，可要求補充資料或繼續處理。"
      />

      <Toolbar>
        <Segmented<Filter>
          value={filter}
          onChange={(value) => {
            setFilter(value);
            setPage(1);
          }}
          options={[
            { value: "pending", label: "待檢查", count: counts.pending },
            { value: "need_more", label: "需補件", count: counts.need_more },
            { value: "approved", label: "已通過", count: counts.approved },
            { value: "", label: "全部", count: counts[""] },
          ]}
        />
      </Toolbar>

      <AsyncBlock state={state} empty={<EmptyState title="目前沒有待檢查的維護結果" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的維護結果" />
          ) : (
            <>
              <div className="stack">
                {data.results.map((result) => (
                  <Panel key={result.result_id}>
                    <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                      <div>
                        <div className="inline">
                          <strong>案件 #{result.ticket_id}</strong>
                          <span>{result.issue_type}</span>
                          <Pill tone={MAINT_RESULT_STATUS_TONE[result.status]}>
                            {MAINT_RESULT_STATUS_LABEL[result.status]}
                          </Pill>
                        </div>
                        <p className="muted small" style={{ marginTop: 4 }}>
                          <Link to={`/trees/${result.tree_id}`}>#{result.tree_id}</Link> {result.tree_address}
                        </p>
                      </div>
                      {result.status === "pending" && (
                        <button className="btn primary small" onClick={() => setTarget(result)}>
                          檢查
                        </button>
                      )}
                    </div>

                    <div className="detail-list" style={{ marginTop: 14 }}>
                      <div>
                        <dt>處理人員</dt>
                        <dd>{result.assignee_name}</dd>
                      </div>
                      <div>
                        <dt>維護日期</dt>
                        <dd>{formatDate(result.work_date)}</dd>
                      </div>
                      <div>
                        <dt>上傳時間</dt>
                        <dd>{formatDateTime(result.submitted_at)}</dd>
                      </div>
                      <div>
                        <dt>原定期限</dt>
                        <dd className={dueText(result.due_date).startsWith("逾期") ? "error" : undefined}>
                          {formatDate(result.due_date)}
                        </dd>
                      </div>
                    </div>

                    <p className="small" style={{ marginTop: 12 }}>
                      {result.content}
                    </p>
                    {result.note && <p className="muted small">備註：{result.note}</p>}
                    <PhotoGrid photos={result.photos} label="處理照片" />

                    {result.reviewed_at && (
                      <p className="muted small" style={{ marginTop: 10 }}>
                        {formatDateTime(result.reviewed_at)} 由 {result.reviewed_by_name} 檢查
                        {result.review_comment && `：${result.review_comment}`}
                      </p>
                    )}
                  </Panel>
                ))}
              </div>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>

      {target && (
        <ReviewModal
          result={target}
          onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            state.reload();
          }}
        />
      )}
    </>
  );
}

function ReviewModal({
  result,
  onClose,
  onDone,
}: {
  result: MaintResultReviewItem;
  onClose: () => void;
  onDone: () => void;
}) {
  const [decision, setDecision] = useState<"approved" | "need_more">("approved");
  const [comment, setComment] = useState("");
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      reviewMaintResult(result.result_id, { status: decision, review_comment: comment }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={`檢查維護結果 — 案件 #${result.ticket_id}`} onClose={onClose}>
      <p className="muted small" style={{ marginBottom: 6 }}>
        {result.assignee_name} 於 {formatDate(result.work_date)} 回報
      </p>
      <p className="small">{result.content}</p>
      <PhotoGrid photos={result.photos} label="處理照片" />

      <form className="form" style={{ marginTop: 16 }} onSubmit={onSubmit}>
        <Field label="檢查結果" required>
          <div className="check-grid">
            <label className={`check-card${decision === "approved" ? " on" : ""}`}>
              <input type="radio" checked={decision === "approved"} onChange={() => setDecision("approved")} />
              <span>
                <strong>通過</strong>
                <span className="muted small" style={{ display: "block" }}>
                  確認問題已解決
                </span>
              </span>
            </label>
            <label className={`check-card${decision === "need_more" ? " on" : ""}`}>
              <input type="radio" checked={decision === "need_more"} onChange={() => setDecision("need_more")} />
              <span>
                <strong>需補件</strong>
                <span className="muted small" style={{ display: "block" }}>
                  退回給處理人員
                </span>
              </span>
            </label>
          </div>
        </Field>

        <Field
          label={decision === "need_more" ? "補件要求" : "檢查意見"}
          required={decision === "need_more"}
          hint={decision === "need_more" ? "請具體說明還需要補充什麼，處理人員會看到這段文字。" : undefined}
        >
          <textarea
            value={comment}
            rows={3}
            required={decision === "need_more"}
            onChange={(e) => setComment(e.target.value)}
          />
        </Field>

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "送出中…" : "送出檢查結果"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
