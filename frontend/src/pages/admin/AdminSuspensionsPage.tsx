import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { createSuspension, liftSuspension, listAdopters, listAdoptions, listSuspensions } from "../../api/endpoints";
import type { AdopterSummary, Suspension } from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  InfoNote,
  Modal,
  Panel,
  PageHeader,
  Pill,
  Section,
  Segmented,
  SuccessNote,
  TableWrap,
} from "../../components/ui";
import { formatDate, formatDateTime, signed } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 管理認養停權（企畫書 1.1.4-7）。
 *
 * 一筆停權可以同時終止多筆認養；停權後保留原有認養紀錄（ADOPTION 以
 * released_at + end_reason = suspended 標記），並將對應路樹重新開放申請。
 * 停權期間不得申請認養；管理員可以復權，恢復申請資格（停權紀錄與已終止的認養保留）。
 */

type RecordFilter = "" | "active" | "lifted";
export default function AdminSuspensionsPage() {
  const [target, setTarget] = useState<AdopterSummary | null>(null);
  const [liftTarget, setLiftTarget] = useState<Suspension | null>(null);
  const [recordFilter, setRecordFilter] = useState<RecordFilter>("active");
  const [lifted, setLifted] = useState<string | null>(null);
  const adopters = useAsync(() => listAdopters(), []);
  const suspensions = useAsync(() => listSuspensions(), []);

  return (
    <>
      <PageHeader
        title="停權管理"
        description="檢視認養人的積分與違規情形；違規過多時可終止其名下一筆或數筆認養資格，改善後可為其復權。"
      />

      <Section title="認養人概況" description="依違規次數由多到少排列。">
        <AsyncBlock state={adopters} empty={<EmptyState title="目前沒有認養人" />}>
          {(list) => (
            <TableWrap>
              <table className="table">
                <thead>
                  <tr>
                    <th>認養人</th>
                    <th className="num">認養中</th>
                    <th className="num">累積積分</th>
                    <th className="num">違規次數</th>
                    <th className="num">累計扣分</th>
                    <th>最近違規</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {list.map((adopter) => (
                    <tr key={adopter.user_id} className={adopter.violation_count >= 2 ? undefined : undefined}>
                      <td>
                        {adopter.user_name}
                        <span className="sub">{adopter.email}</span>
                      </td>
                      <td className="num">{adopter.current_adoptions}</td>
                      <td className={`num${adopter.total_points < 0 ? " error" : ""}`}>{signed(adopter.total_points)}</td>
                      <td className="num">
                        {adopter.violation_count ? (
                          <Pill tone={adopter.violation_count >= 2 ? "error" : "warn"}>{adopter.violation_count}</Pill>
                        ) : (
                          <span className="muted">0</span>
                        )}
                      </td>
                      <td className="num">{adopter.points_deducted ? `−${adopter.points_deducted}` : "—"}</td>
                      <td className="nowrap small muted">
                        {adopter.last_violation_at ? formatDate(adopter.last_violation_at) : "—"}
                      </td>
                      <td className="actions">
                        <div>
                          {adopter.suspended ? (
                            <Pill tone="error">停權中</Pill>
                          ) : (
                            adopter.suspension_count > 0 && <Pill tone="warn">曾停權 {adopter.suspension_count} 次</Pill>
                          )}
                          {adopter.current_adoptions > 0 && (
                            <button className="btn small danger" onClick={() => setTarget(adopter)}>
                              終止認養
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </AsyncBlock>
      </Section>

      <Section
        title="停權紀錄"
        description="停權期間不得申請認養。復權後即可重新申請，原有紀錄與已終止的認養都會保留。"
        actions={
          <Segmented<RecordFilter>
            value={recordFilter}
            onChange={setRecordFilter}
            options={[
              { value: "active", label: "停權中", count: suspensions.data?.filter((s) => s.is_active).length },
              { value: "lifted", label: "已復權" },
              { value: "", label: "全部" },
            ]}
          />
        }
      >
        {lifted && <SuccessNote message={lifted} />}
        <AsyncBlock state={suspensions} empty={<EmptyState title="目前沒有停權紀錄" />}>
          {(all) => {
            const list = all.filter((s) => !recordFilter || s.is_active === (recordFilter === "active"));
            return list.length === 0 ? (
              <EmptyState title={recordFilter === "active" ? "目前沒有停權中的使用者" : "沒有符合條件的停權紀錄"} />
            ) : (
              <div className="stack">
                {list.map((s) => (
                  <Panel key={s.suspension_id}>
                    <div className="inline" style={{ justifyContent: "space-between" }}>
                      <div className="inline">
                        <strong>停權 #{s.suspension_id}</strong>
                        <span>{s.user_name}</span>
                        {s.is_active ? <Pill tone="error">停權中</Pill> : <Pill tone="ok">已復權</Pill>}
                        <Pill>終止 {s.terminated_applications.length} 筆認養</Pill>
                      </div>
                      <div className="inline">
                        <span className="muted small">{formatDateTime(s.suspended_at)}</span>
                        {s.is_active && (
                          <button
                            className="btn small primary"
                            onClick={() => {
                              setLifted(null);
                              setLiftTarget(s);
                            }}
                          >
                            復權
                          </button>
                        )}
                      </div>
                    </div>
                    <p className="small" style={{ marginTop: 8 }}>
                      {s.reason}
                    </p>
                    <p className="muted small" style={{ marginTop: 6 }}>
                      執行人：{s.suspended_by_name} · 終止的認養編號：
                      {s.terminated_applications.map((id) => `#${id}`).join("、") || "—"}
                    </p>
                    {!s.is_active && (
                      <div className="note note-info small" style={{ marginTop: 10, display: "block" }}>
                        <strong>已復權</strong>（{s.lifted_by_name} · {formatDateTime(s.lifted_at)}）
                        <br />
                        原因：{s.lift_reason}
                      </div>
                    )}
                  </Panel>
                ))}
              </div>
            );
          }}
        </AsyncBlock>
      </Section>

      {liftTarget && (
        <LiftModal
          suspension={liftTarget}
          onClose={() => setLiftTarget(null)}
          onDone={(s) => {
            setLiftTarget(null);
            setLifted(`已為 ${s.user_name} 復權，該使用者現在可以重新申請認養。`);
            adopters.reload();
            suspensions.reload();
          }}
        />
      )}

      {target && (
        <SuspendModal
          adopter={target}
          onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            adopters.reload();
            suspensions.reload();
          }}
        />
      )}
    </>
  );
}

function SuspendModal({
  adopter,
  onClose,
  onDone,
}: {
  adopter: AdopterSummary;
  onClose: () => void;
  onDone: () => void;
}) {
  const adoptions = useAsync(() => listAdoptions({ user_id: adopter.user_id, current: true }), [adopter.user_id]);
  const [selected, setSelected] = useState<number[]>([]);
  const [reason, setReason] = useState("");
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (selected.length === 0) {
      action.setError("請至少選擇一筆要終止的認養");
      return;
    }
    const ok = await action.run(() =>
      createSuspension({ user_id: adopter.user_id, reason, application_ids: selected }),
    );
    if (ok) onDone();
  }

  function toggle(id: number) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  return (
    <Modal title={`終止 ${adopter.user_name} 的認養資格`} onClose={onClose} width={620}>
      <InfoNote>
        停權不會刪除任何資料：原有的認養紀錄、維護日誌與違規紀錄都會保留，認養關係只是標記結束原因為「停權」，
        對應的路樹會重新開放申請。
      </InfoNote>

      <AsyncBlock state={adoptions}>
        {(list) => (
          <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
            <Field label="要終止的認養" required>
              {list.length === 0 ? (
                <p className="muted small">這位使用者目前沒有進行中的認養。</p>
              ) : (
                <>
                  <div className="btn-row" style={{ marginBottom: 8 }}>
                    <button type="button" className="btn small" onClick={() => setSelected(list.map((a) => a.application_id))}>
                      全選
                    </button>
                    <button type="button" className="btn small" onClick={() => setSelected([])}>
                      清除
                    </button>
                  </div>
                  <div className="stack" style={{ gap: 8 }}>
                    {list.map((a) => (
                      <label
                        key={a.application_id}
                        className={`check-card${selected.includes(a.application_id) ? " on" : ""}`}
                      >
                        <input
                          type="checkbox"
                          checked={selected.includes(a.application_id)}
                          onChange={() => toggle(a.application_id)}
                        />
                        <span>
                          <strong>
                            <Link to={`/trees/${a.tree_id}`}>#{a.tree_id}</Link> {a.tree_address}
                          </strong>
                          <span className="muted small" style={{ display: "block" }}>
                            自 {formatDate(a.adopted_at)} 起 · 日誌 {a.log_count} 篇 · 積分 {signed(a.net_points)} ·
                            違規 {a.violation_count} 次
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>
                </>
              )}
            </Field>

            <Field label="停權原因" required hint="會保留在停權紀錄中。">
              <textarea
                value={reason}
                rows={3}
                placeholder="例如：連續三個月未提交維護日誌，且樹木因疏於照護出現病蟲害。"
                onChange={(e) => setReason(e.target.value)}
                required
              />
            </Field>

            {action.error && <ErrorNote message={action.error} />}

            <div className="btn-row">
              <button className="btn danger" disabled={action.busy || list.length === 0}>
                {action.busy ? "送出中…" : `終止 ${selected.length} 筆認養`}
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

function LiftModal({
  suspension,
  onClose,
  onDone,
}: {
  suspension: Suspension;
  onClose: () => void;
  onDone: (suspension: Suspension) => void;
}) {
  const [reason, setReason] = useState("");
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    let updated: Suspension | null = null;
    const ok = await action.run(async () => {
      updated = await liftSuspension(suspension.suspension_id, { reason: reason.trim() });
    });
    if (ok && updated) onDone(updated);
  }

  return (
    <Modal title={`為 ${suspension.user_name} 復權`} onClose={onClose} width={560}>
      <InfoNote>
        復權後 {suspension.user_name} 可以重新申請認養。停權時終止的
        {suspension.terminated_applications.length} 筆認養不會恢復，停權與復權紀錄都會保留，
        之後審核其申請時會顯示「曾停權」。
      </InfoNote>
      <p className="muted small" style={{ marginTop: 10 }}>
        停權原因（{formatDateTime(suspension.suspended_at)}）：{suspension.reason}
      </p>
      <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
        <Field label="復權原因" required hint="會保留在停權紀錄中。">
          <textarea
            value={reason}
            rows={3}
            maxLength={500}
            placeholder="例如：已完成照護講習並承諾按時提交日誌。"
            onChange={(e) => setReason(e.target.value)}
            autoFocus
          />
        </Field>
        {action.error && <ErrorNote message={action.error} />}
        <div className="btn-row">
          <button className="btn primary" disabled={action.busy || !reason.trim()}>
            {action.busy ? "處理中…" : "確認復權"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
