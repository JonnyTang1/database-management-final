import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { assignWish, listSpecies, listWishes, listWorkers, reviewWish } from "../../api/endpoints";
import {
  ROOT_AGGRESSIVENESS_LABEL,
  WISH_STATUS_LABEL,
  WISH_STATUS_TONE,
  type Wish,
  type WishStatus,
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
import { formatDate, formatDateTime } from "../../lib/format";
import { useAction, useAsync, useTabCounts } from "../../lib/hooks";

const PAGE_SIZE = 10;

type Filter = WishStatus | "";
const FILTERS: readonly Filter[] = ["submitted", "approved", "planted", "rejected", ""];

/** 審核及分派種樹許願（企畫書 1.1.4-9）。 */
export default function AdminWishesPage() {
  const [filter, setFilter] = useState<Filter>("submitted");
  const [page, setPage] = useState(1);
  const [assignTarget, setAssignTarget] = useState<Wish | null>(null);
  const action = useAction();

  const wishes = useAsync(() => listWishes({ status: filter, page, page_size: PAGE_SIZE }), [filter, page]);
  // 各標籤的件數，列表重新載入後一併更新
  const counts = useTabCounts(FILTERS, (f) => listWishes({ status: f, page_size: 1 }), wishes.data);
  const species = useAsync(() => listSpecies(), []);

  return (
    <>
      <PageHeader
        title="種樹許願審核"
        description="依申請地點的種植條件與維護資源決定是否核准；核准後再依維護人員的服務範圍指定執行人員。"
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
            { value: "approved", label: "待種植", count: counts.approved },
            { value: "planted", label: "已種植", count: counts.planted },
            { value: "rejected", label: "已駁回", count: counts.rejected },
            { value: "", label: "全部", count: counts[""] },
          ]}
        />
      </Toolbar>

      {action.error && <ErrorNote message={action.error} />}

      <AsyncBlock state={wishes} empty={<EmptyState title="目前沒有待審核的許願" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的許願" />
          ) : (
            <>
              <div className="stack">
                {data.results.map((wish) => {
                  const trait = (species.data ?? []).find((s) => s.spc_common === wish.wished_species);
                  return (
                    <Panel key={wish.wish_id}>
                      <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                        <div>
                          <div className="inline">
                            <strong>許願 #{wish.wish_id}</strong>
                            <Pill tone={WISH_STATUS_TONE[wish.status]}>{WISH_STATUS_LABEL[wish.status]}</Pill>
                          </div>
                          <p style={{ marginTop: 6 }}>{wish.address}</p>
                          <p className="muted small">
                            希望樹種 {wish.wished_species} · 座標 {wish.lat.toFixed(5)}, {wish.lng.toFixed(5)}
                            {wish.zipcode && ` · 推定郵遞區號 ${wish.zipcode}`}
                          </p>
                          <p className="muted small">
                            提出人 {wish.requester_name} · {formatDateTime(wish.created_at)}
                          </p>
                        </div>
                        <div className="btn-row">
                          {wish.status === "submitted" && (
                            <>
                              <button
                                className="btn primary small"
                                disabled={action.busy}
                                onClick={() =>
                                  action
                                    .run(() => reviewWish(wish.wish_id, { status: "approved" }))
                                    .then((ok) => ok && wishes.reload())
                                }
                              >
                                核准
                              </button>
                              <button
                                className="btn danger small"
                                disabled={action.busy}
                                onClick={() =>
                                  action
                                    .run(() => reviewWish(wish.wish_id, { status: "rejected" }))
                                    .then((ok) => ok && wishes.reload())
                                }
                              >
                                不核准
                              </button>
                            </>
                          )}
                          {wish.status === "approved" && (
                            <button className="btn small" onClick={() => setAssignTarget(wish)}>
                              {wish.worker_name ? "重新指定人員" : "指定種植人員"}
                            </button>
                          )}
                          {wish.status === "planted" && wish.new_tree_id && (
                            <Link className="btn small" to={`/trees/${wish.new_tree_id}`}>
                              路樹 #{wish.new_tree_id}
                            </Link>
                          )}
                        </div>
                      </div>

                      {trait && (
                        <div className="note note-info small" style={{ marginTop: 12 }}>
                          樹種特性：成樹高度 {trait.mature_height ? `${trait.mature_height} 公尺` : "未登錄"} · 根系侵略性{" "}
                          {trait.root_aggressiveness ? ROOT_AGGRESSIVENESS_LABEL[trait.root_aggressiveness] : "未登錄"} ·{" "}
                          {trait.near_wire_ok ? "可種於電線下方" : "不適合種於電線下方"}
                        </div>
                      )}

                      {wish.reviewed_at && (
                        <p className="muted small" style={{ marginTop: 10 }}>
                          {formatDate(wish.reviewed_at)} 由 {wish.reviewed_by_name} 審核
                          {wish.worker_name && ` · 指派給 ${wish.worker_name}`}
                        </p>
                      )}
                    </Panel>
                  );
                })}
              </div>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>

      {assignTarget && (
        <AssignWorkerModal
          wish={assignTarget}
          onClose={() => setAssignTarget(null)}
          onDone={() => {
            setAssignTarget(null);
            wishes.reload();
          }}
        />
      )}
    </>
  );
}

function AssignWorkerModal({ wish, onClose, onDone }: { wish: Wish; onClose: () => void; onDone: () => void }) {
  const workers = useAsync(() => listWorkers(), []);
  const [workerId, setWorkerId] = useState<number | null>(wish.worker_id);
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (workerId === null) {
      action.setError("請選擇維護人員");
      return;
    }
    const ok = await action.run(() => assignWish(wish.wish_id, { worker_id: workerId }));
    if (ok) onDone();
  }

  const inArea = (workers.data ?? []).filter((w) => wish.zipcode && w.zipcodes.includes(wish.zipcode));
  const others = (workers.data ?? []).filter((w) => !inArea.includes(w));

  return (
    <Modal title={`指定種植人員 — 許願 #${wish.wish_id}`} onClose={onClose} width={620}>
      <p className="muted small" style={{ marginBottom: 12 }}>
        {wish.address}
        {wish.zipcode && ` · 推定郵遞區號 ${wish.zipcode}`}
      </p>

      <AsyncBlock state={workers}>
        {() => (
          <form className="form" onSubmit={onSubmit}>
            {inArea.length > 0 && (
              <Field label="服務範圍涵蓋此地點的維護人員">
                <div className="check-grid">
                  {inArea.map((worker) => (
                    <WorkerOption key={worker.user_id} worker={worker} checked={workerId === worker.user_id} onSelect={setWorkerId} />
                  ))}
                </div>
              </Field>
            )}

            {inArea.length === 0 && (
              <InfoNote>沒有服務範圍涵蓋這個地點的維護人員，可指定其他人員，或先到「人員範圍」調整服務範圍。</InfoNote>
            )}

            {others.length > 0 && (
              <Field label={inArea.length > 0 ? "其他維護人員" : "維護人員"}>
                <div className="check-grid">
                  {others.map((worker) => (
                    <WorkerOption key={worker.user_id} worker={worker} checked={workerId === worker.user_id} onSelect={setWorkerId} />
                  ))}
                </div>
              </Field>
            )}

            {action.error && <ErrorNote message={action.error} />}

            <div className="btn-row">
              <button className="btn primary" disabled={action.busy}>
                {action.busy ? "送出中…" : "確認指定"}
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

function WorkerOption({
  worker,
  checked,
  onSelect,
}: {
  worker: { user_id: number; name: string; employment_type: string; zipcodes: string[]; open_assignments: number };
  checked: boolean;
  onSelect: (id: number) => void;
}) {
  return (
    <label className={`check-card${checked ? " on" : ""}`}>
      <input type="radio" name="worker" checked={checked} onChange={() => onSelect(worker.user_id)} />
      <span>
        <strong>{worker.name}</strong>
        <span className="muted small" style={{ display: "block" }}>
          {worker.zipcodes.join("、") || "尚未設定範圍"} · 手上 {worker.open_assignments} 件
        </span>
      </span>
    </label>
  );
}
