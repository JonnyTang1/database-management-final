import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { listApplications, reviewApplication } from "../../api/endpoints";
import {
  APPLICATION_STATUS_LABEL,
  APPLICATION_STATUS_TONE,
  type AdoptionApplicationReviewItem,
  type ApplicationStatus,
} from "../../api/types";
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
  Pill,
  Segmented,
  Toolbar,
} from "../../components/ui";
import { formatDate, formatDateTime, signed } from "../../lib/format";
import { useAction, useAsync, useTabCounts } from "../../lib/hooks";

const PAGE_SIZE = 10;

type Filter = ApplicationStatus | "";
const FILTERS: readonly Filter[] = ["submitted", "approved", "rejected", ""];

/** 審核認養申請（企畫書 1.1.4-4）：依申請人的過去紀錄、評分與目前認養數量評估。 */
export default function AdminAdoptionsPage() {
  const [filter, setFilter] = useState<Filter>("submitted");
  const [page, setPage] = useState(1);
  const [target, setTarget] = useState<AdoptionApplicationReviewItem | null>(null);
  const state = useAsync(() => listApplications({ status: filter, page, page_size: PAGE_SIZE }), [filter, page]);
  // 各標籤的件數，列表重新載入後一併更新
  const counts = useTabCounts(FILTERS, (f) => listApplications({ status: f, page_size: 1 }), state.data);

  return (
    <>
      <PageHeader
        title="認養申請審核"
        description="查詢申請人的過去認養紀錄、累積積分與違規次數，評估照護能力後給予核准或不核准。"
      />

      <Toolbar>
        <Segmented<Filter>
          value={filter}
          onChange={(value) => {
            setFilter(value);
            setPage(1);
          }}
          options={[
            { value: "submitted", label: "待審核", count: counts.submitted },
            { value: "approved", label: "已核准", count: counts.approved },
            { value: "rejected", label: "已駁回", count: counts.rejected },
            { value: "", label: "全部", count: counts[""] },
          ]}
        />
      </Toolbar>

      <AsyncBlock state={state} empty={<EmptyState title="目前沒有待審核的認養申請" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的申請" />
          ) : (
            <>
              <div className="stack">
                {data.results.map((app) => (
                  <Panel key={app.application_id}>
                    <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                      <div>
                        <div className="inline">
                          <strong>申請 #{app.application_id}</strong>
                          <Pill tone={APPLICATION_STATUS_TONE[app.status]}>{APPLICATION_STATUS_LABEL[app.status]}</Pill>
                          {app.applicant_suspended ? (
                            <Pill tone="error">停權中</Pill>
                          ) : (
                            app.applicant_suspension_count > 0 && (
                              <Pill tone="warn">曾停權 {app.applicant_suspension_count} 次</Pill>
                            )
                          )}
                        </div>
                        <p style={{ marginTop: 6 }}>
                          <strong>{app.user_name}</strong> 申請認養{" "}
                          <Link to={`/trees/${app.tree_id}`}>#{app.tree_id}</Link> {app.tree_address}
                        </p>
                        <p className="muted small">
                          {app.tree_spc_common ?? "未登錄樹種"} · {app.tree_zipcode} · 申請時間{" "}
                          {formatDateTime(app.applied_at)}
                        </p>
                      </div>
                      {app.status === "submitted" && (
                        <button className="btn primary small" onClick={() => setTarget(app)}>
                          審核
                        </button>
                      )}
                    </div>

                    <div className="metric-grid" style={{ marginTop: 14, marginBottom: 0 }}>
                      <div className="metric">
                        <span className="metric-label">目前認養數</span>
                        <span className="metric-value">{app.applicant_current_adoptions}</span>
                      </div>
                      <div className={`metric${app.applicant_total_points < 0 ? " metric-error" : app.applicant_total_points > 0 ? " metric-ok" : ""}`}>
                        <span className="metric-label">累積積分</span>
                        <span className="metric-value">{signed(app.applicant_total_points)}</span>
                      </div>
                      <div className={`metric${app.applicant_violation_count ? " metric-warn" : ""}`}>
                        <span className="metric-label">違規次數</span>
                        <span className="metric-value">{app.applicant_violation_count}</span>
                      </div>
                    </div>

                    {app.reviewed_at && (
                      <p className="muted small" style={{ marginTop: 12 }}>
                        {formatDate(app.reviewed_at)} 由 {app.reviewed_by_name} 審核
                        {app.review_note && `：${app.review_note}`}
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
          app={target}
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
  app,
  onClose,
  onDone,
}: {
  app: AdoptionApplicationReviewItem;
  onClose: () => void;
  onDone: () => void;
}) {
  const [decision, setDecision] = useState<"approved" | "rejected">("approved");
  const [note, setNote] = useState("");
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => reviewApplication(app.application_id, { status: decision, review_note: note }));
    if (ok) onDone();
  }

  return (
    <Modal title={`審核認養申請 #${app.application_id}`} onClose={onClose}>
      <p className="small">
        {app.user_name} 申請認養路樹 #{app.tree_id}（{app.tree_address}）
      </p>
      <p className="muted small" style={{ marginTop: 4 }}>
        目前認養 {app.applicant_current_adoptions} 棵 · 累積積分 {signed(app.applicant_total_points)} · 違規{" "}
        {app.applicant_violation_count} 次
      </p>

      {app.applicant_suspended ? (
        <div className="note note-error" style={{ marginTop: 12 }}>
          這位申請人目前停權中，無法核准。若要核准，請先到「停權管理」為其復權。
        </div>
      ) : (
        app.applicant_suspension_count > 0 && (
          <div className="note note-warn" style={{ marginTop: 12 }}>
            這位申請人曾被停權 {app.applicant_suspension_count} 次（已復權），核准前請確認已了解其過去的違規情形。
          </div>
        )
      )}
      {app.applicant_current_adoptions >= 3 && (
        <InfoNote>申請人目前已認養 {app.applicant_current_adoptions} 棵樹，請一併評估是否有餘力照護。</InfoNote>
      )}

      <form className="form" style={{ marginTop: 16 }} onSubmit={onSubmit}>
        <Field label="審核結果" required>
          <div className="check-grid">
            <label className={`check-card${decision === "approved" ? " on" : ""}`}>
              <input type="radio" checked={decision === "approved"} onChange={() => setDecision("approved")} />
              <span>
                <strong>核准</strong>
                <span className="muted small" style={{ display: "block" }}>
                  建立認養關係
                </span>
              </span>
            </label>
            <label className={`check-card${decision === "rejected" ? " on" : ""}`}>
              <input type="radio" checked={decision === "rejected"} onChange={() => setDecision("rejected")} />
              <span>
                <strong>不核准</strong>
                <span className="muted small" style={{ display: "block" }}>
                  樹木維持開放申請
                </span>
              </span>
            </label>
          </div>
        </Field>

        <Field label="審核說明" hint="申請人會在「我的認養」看到這段說明。">
          <textarea value={note} rows={3} onChange={(e) => setNote(e.target.value)} />
        </Field>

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
