import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import {
  listApplications,
  listCareLogs,
  listMyAdoptions,
  listViolations,
  releaseAdoption,
  submitCareLog,
  listMySuspensions,
} from "../../api/endpoints";
import {
  ADOPTION_END_REASON_LABEL,
  APPLICATION_STATUS_LABEL,
  APPLICATION_STATUS_TONE,
  CARE_LOG_STATUS_LABEL,
  CARE_LOG_STATUS_TONE,
  type Adoption,
  type Suspension,
} from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  Metric,
  MetricGrid,
  Modal,
  Panel,
  PageHeader,
  PhotoGrid,
  PhotoInput,
  Pill,
  Section,
  TableWrap,
} from "../../components/ui";
import { formatDate, formatDateTime, signed, todayString } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 我的認養（企畫書 1.1.2-3、1.1.2-4）。
 *
 * 一頁集中顯示：申請狀態、認養中的樹與積分、維護日誌、違規紀錄。
 * 積分是衍生資料（已核准日誌積分 − 違規扣分，見企畫書假設 A7），
 * 由後端彙總後回傳，前端只負責顯示。
 */
export default function MyAdoptionsPage() {
  const [logTarget, setLogTarget] = useState<Adoption | null>(null);

  const adoptions = useAsync(() => listMyAdoptions(), []);
  const applications = useAsync(() => listApplications({ mine: true, page_size: 50 }), []);
  const logs = useAsync(() => listCareLogs({ mine: true, page_size: 50 }), []);
  const violations = useAsync(() => listViolations({ mine: true }), []);
  const suspensions = useAsync(() => listMySuspensions(), []);
  const activeSuspensions = (suspensions.data ?? []).filter((s) => s.is_active);
  const suspended = activeSuspensions.length > 0;
  const release = useAction();

  const current = (adoptions.data ?? []).filter((a) => a.released_at === null);
  const past = (adoptions.data ?? []).filter((a) => a.released_at !== null);
  const pendingApplications = (applications.data?.results ?? []).filter((a) => a.status === "submitted");
  const decidedApplications = (applications.data?.results ?? []).filter((a) => a.status !== "submitted");
  const totalPoints = (adoptions.data ?? []).reduce((sum, a) => sum + a.net_points, 0);

  function reloadAll() {
    adoptions.reload();
    logs.reload();
    violations.reload();
  }

  return (
    <>
      <PageHeader
        title="我的認養"
        description="管理認養中的路樹、提交維護日誌並查看積分與違規紀錄。"
        actions={
          !suspended && (
            <Link className="btn primary" to="/trees?adoptable=1">
              尋找可認養的樹
            </Link>
          )
        }
      />

      <SuspensionNotice suspensions={suspensions.data ?? []} />

      <MetricGrid>
        <Metric label="認養中" value={current.length} sub={`歷史認養 ${past.length} 筆`} />
        <Metric
          label="累積積分"
          value={signed(totalPoints)}
          sub="已核准日誌積分 − 違規扣分"
          tone={totalPoints < 0 ? "error" : totalPoints > 0 ? "ok" : undefined}
        />
        <Metric label="審核中的日誌" value={(logs.data?.results ?? []).filter((l) => l.status === "submitted").length} />
        <Metric
          label="違規紀錄"
          value={(violations.data ?? []).length}
          tone={(violations.data ?? []).length ? "warn" : undefined}
        />
      </MetricGrid>

      {release.error && <ErrorNote message={release.error} />}

      {pendingApplications.length > 0 && (
        <Section title="審核中的申請">
          <TableWrap>
            <table className="table">
              <thead>
                <tr>
                  <th>申請</th>
                  <th>路樹</th>
                  <th>申請時間</th>
                  <th>狀態</th>
                </tr>
              </thead>
              <tbody>
                {pendingApplications.map((app) => (
                  <tr key={app.application_id}>
                    <td className="num">#{app.application_id}</td>
                    <td className="wrap">
                      <Link to={`/trees/${app.tree_id}`}>#{app.tree_id}</Link>
                      <span className="sub">{app.tree_address}</span>
                    </td>
                    <td className="nowrap">{formatDate(app.applied_at)}</td>
                    <td>
                      <Pill tone={APPLICATION_STATUS_TONE[app.status]}>{APPLICATION_STATUS_LABEL[app.status]}</Pill>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Section>
      )}

      <Section title="認養中的路樹" description="請依規定定期提交維護日誌，經管理員審核後取得積分。">
        <AsyncBlock
          state={adoptions}
          empty={
            <EmptyState
              title="目前沒有認養中的路樹"
              hint={suspended ? "停權期間無法申請新的認養。" : "在路樹查詢頁勾選「只看可申請認養」就能找到開放認養的樹。"}
              action={
                !suspended && (
                  <Link className="btn primary" to="/trees?adoptable=1">
                    尋找可認養的樹
                  </Link>
                )
              }
            />
          }
        >
          {() =>
            current.length === 0 ? (
              <EmptyState
                title="目前沒有認養中的路樹"
                hint={suspended ? "停權期間無法申請新的認養。" : undefined}
                action={
                  !suspended && (
                    <Link className="btn primary" to="/trees?adoptable=1">
                      尋找可認養的樹
                    </Link>
                  )
                }
              />
            ) : (
              <div className="stack">
                {current.map((adoption) => (
                  <Panel key={adoption.application_id}>
                    <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                      <div>
                        <div className="inline">
                          <strong>
                            <Link to={`/trees/${adoption.tree_id}`}>#{adoption.tree_id}</Link>
                          </strong>
                          <span>{adoption.tree_address}</span>
                          {adoption.net_points < 0 && <Pill tone="error">積分為負</Pill>}
                        </div>
                        <p className="muted small" style={{ marginTop: 4 }}>
                          {adoption.tree_spc_common ?? "未登錄樹種"} · 自 {formatDate(adoption.adopted_at)} 起認養 ·
                          最近一次已核准日誌：{adoption.last_log_date ? formatDate(adoption.last_log_date) : "尚無"}
                        </p>
                      </div>
                      <div className="btn-row">
                        <button className="btn primary small" onClick={() => setLogTarget(adoption)}>
                          提交維護日誌
                        </button>
                        <button
                          className="btn danger small"
                          disabled={release.busy}
                          onClick={() => {
                            if (!window.confirm(`確定要結束對路樹 #${adoption.tree_id} 的認養嗎？結束後這棵樹會重新開放申請。`)) return;
                            void release.run(() => releaseAdoption(adoption.application_id)).then(reloadAll);
                          }}
                        >
                          結束認養
                        </button>
                      </div>
                    </div>

                    <div className="metric-grid" style={{ marginTop: 14, marginBottom: 0 }}>
                      <Metric label="日誌積分" value={adoption.points_earned} tone="ok" />
                      <Metric label="違規扣分" value={adoption.points_deducted} tone={adoption.points_deducted ? "error" : undefined} />
                      <Metric label="淨積分" value={signed(adoption.net_points)} />
                      <Metric label="已提交日誌" value={adoption.log_count} sub={`違規 ${adoption.violation_count} 次`} />
                    </div>
                  </Panel>
                ))}
              </div>
            )
          }
        </AsyncBlock>
      </Section>

      <Section title="維護日誌" description="提交後由管理員審核並給予積分；駁回的日誌不計分。">
        <AsyncBlock state={logs} empty={<EmptyState title="還沒有提交過維護日誌" />}>
          {(data) =>
            data.results.length === 0 ? (
              <EmptyState title="還沒有提交過維護日誌" />
            ) : (
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>維護日期</th>
                      <th>路樹</th>
                      <th className="wrap">工作內容</th>
                      <th>狀態</th>
                      <th className="num">積分</th>
                      <th>審核時間</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((log) => (
                      <tr key={log.log_id}>
                        <td className="nowrap">{formatDate(log.work_date)}</td>
                        <td className="wrap">
                          <Link to={`/trees/${log.tree_id}`}>#{log.tree_id}</Link>
                          <span className="sub">{log.tree_address}</span>
                        </td>
                        <td className="wrap">
                          {log.content}
                          {log.note && <span className="sub">備註：{log.note}</span>}
                          <PhotoGrid photos={log.photos} />
                        </td>
                        <td>
                          <Pill tone={CARE_LOG_STATUS_TONE[log.status]}>{CARE_LOG_STATUS_LABEL[log.status]}</Pill>
                        </td>
                        <td className="num">{log.status === "approved" ? `+${log.points_earned}` : "—"}</td>
                        <td className="nowrap muted small">{log.reviewed_at ? formatDate(log.reviewed_at) : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )
          }
        </AsyncBlock>
      </Section>

      {(violations.data ?? []).length > 0 && (
        <Section title="違規紀錄" description="因未依規定提交日誌或疏於維護而扣分的紀錄。">
          <TableWrap>
            <table className="table">
              <thead>
                <tr>
                  <th>時間</th>
                  <th>路樹</th>
                  <th className="wrap">原因</th>
                  <th>關聯案件</th>
                  <th className="num">扣分</th>
                </tr>
              </thead>
              <tbody>
                {(violations.data ?? []).map((v) => (
                  <tr key={v.violation_id}>
                    <td className="nowrap">{formatDate(v.recorded_at)}</td>
                    <td className="wrap">
                      <Link to={`/trees/${v.tree_id}`}>#{v.tree_id}</Link>
                      <span className="sub">{v.tree_address}</span>
                    </td>
                    <td className="wrap">{v.reason}</td>
                    <td className="num">{v.ticket_id ? `#${v.ticket_id}` : "—"}</td>
                    <td className="num error">−{v.points_deducted}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Section>
      )}

      {past.length > 0 && (
        <Section title="歷史認養">
          <TableWrap>
            <table className="table">
              <thead>
                <tr>
                  <th>路樹</th>
                  <th>認養期間</th>
                  <th>結束原因</th>
                  <th className="num">淨積分</th>
                </tr>
              </thead>
              <tbody>
                {past.map((a) => (
                  <tr key={a.application_id}>
                    <td className="wrap">
                      <Link to={`/trees/${a.tree_id}`}>#{a.tree_id}</Link>
                      <span className="sub">{a.tree_address}</span>
                    </td>
                    <td className="nowrap small">
                      {formatDate(a.adopted_at)} ～ {formatDate(a.released_at)}
                    </td>
                    <td>{a.end_reason ? ADOPTION_END_REASON_LABEL[a.end_reason] : "—"}</td>
                    <td className="num">{signed(a.net_points)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Section>
      )}

      {decidedApplications.length > 0 && (
        <Section title="歷史申請">
          <TableWrap>
            <table className="table">
              <thead>
                <tr>
                  <th>申請</th>
                  <th>路樹</th>
                  <th>申請時間</th>
                  <th>結果</th>
                  <th className="wrap">審核說明</th>
                </tr>
              </thead>
              <tbody>
                {decidedApplications.map((app) => (
                  <tr key={app.application_id}>
                    <td className="num">#{app.application_id}</td>
                    <td className="wrap">
                      <Link to={`/trees/${app.tree_id}`}>#{app.tree_id}</Link>
                      <span className="sub">{app.tree_address}</span>
                    </td>
                    <td className="nowrap">{formatDate(app.applied_at)}</td>
                    <td>
                      <Pill tone={APPLICATION_STATUS_TONE[app.status]}>{APPLICATION_STATUS_LABEL[app.status]}</Pill>
                    </td>
                    <td className="wrap muted small">{app.review_note ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Section>
      )}

      {logTarget && (
        <CareLogModal
          adoption={logTarget}
          onClose={() => setLogTarget(null)}
          onDone={() => {
            setLogTarget(null);
            logs.reload();
            adoptions.reload();
          }}
        />
      )}
    </>
  );
}

function CareLogModal({
  adoption,
  onClose,
  onDone,
}: {
  adoption: Adoption;
  onClose: () => void;
  onDone: () => void;
}) {
  const [workDate, setWorkDate] = useState(todayString());
  const [content, setContent] = useState("");
  const [note, setNote] = useState("");
  const [photos, setPhotos] = useState<string[]>([]);
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      submitCareLog({
        application_id: adoption.application_id,
        work_date: workDate,
        content,
        note,
        photo_urls: photos,
      }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={`提交維護日誌 — 路樹 #${adoption.tree_id}`} onClose={onClose}>
      <p className="muted small" style={{ marginBottom: 14 }}>
        {adoption.tree_address}
        {adoption.last_log_date && ` · 上次已核准日誌：${formatDateTime(adoption.last_log_date)}`}
      </p>

      <form className="form" onSubmit={onSubmit}>
        <Field label="維護日期" required>
          <input type="date" value={workDate} max={todayString()} onChange={(e) => setWorkDate(e.target.value)} required />
        </Field>

        <Field label="工作內容" required hint="例如澆水量、除草範圍、是否施肥或修剪。">
          <textarea value={content} rows={4} onChange={(e) => setContent(e.target.value)} required />
        </Field>

        <Field label="備註">
          <textarea value={note} rows={2} onChange={(e) => setNote(e.target.value)} />
        </Field>

        <Field label="照片" hint="管理員會依照片審核給分，建議拍攝可辨識樹木與維護成果的角度。">
          <PhotoInput prefix="logs" value={photos} onChange={setPhotos} />
        </Field>

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "送出中…" : "送出日誌"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}

/**
 * 停權狀態提示：停權中顯示原因與影響；已全部復權時顯示一行歷史紀錄。
 * 沒有任何停權紀錄時不顯示。
 */
function SuspensionNotice({ suspensions }: { suspensions: Suspension[] }) {
  if (suspensions.length === 0) return null;
  const active = suspensions.filter((s) => s.is_active);

  if (active.length === 0) {
    const last = suspensions[0];
    return (
      <div className="note note-info small" style={{ display: "block", marginBottom: 16 }}>
        你的認養資格曾於 {formatDate(last.suspended_at)} 被停權，已於 {formatDate(last.lifted_at)}{" "}
        恢復，現在可以正常申請認養。
        {suspensions.length > 1 && `（共停權過 ${suspensions.length} 次）`}
        請持續依規定提交維護日誌，再次違規過多仍可能被停權。
      </div>
    );
  }

  return (
    <div className="note note-error" style={{ display: "block", marginBottom: 16 }} role="alert">
      <strong>你的認養資格目前停權中</strong>
      <p className="small" style={{ marginTop: 6 }}>
        停權期間無法申請新的認養。下列停權所終止的認養已經結束，相關紀錄、日誌與積分都會保留；
        若你仍有其他進行中的認養，可以照常提交維護日誌。如需恢復資格，請與管理員聯繫。
      </p>
      <ul className="small" style={{ margin: "8px 0 0", paddingLeft: 20 }}>
        {active.map((s) => (
          <li key={s.suspension_id}>
            {formatDate(s.suspended_at)} 起停權：{s.reason}
            {s.terminated_applications.length > 0 &&
              `（終止認養 ${s.terminated_applications.map((id) => `#${id}`).join("、")}）`}
          </li>
        ))}
      </ul>
    </div>
  );
}
