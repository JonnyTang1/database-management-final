import { useEffect, useMemo, useState } from "react";

import { listWorkers, listZipcodes, listZipcodesGeo, unlockWorkerArea, updateWorkerArea } from "../../api/endpoints";
import { AREA_SOURCE_LABEL, EMPLOYMENT_TYPE_LABEL, type Worker } from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  InfoNote,
  Modal,
  PageHeader,
  Pill,
  Section,
  TableWrap,
} from "../../components/ui";
import ZipcodeAreaPicker from "../../components/map/ZipcodeAreaPicker";
import { FieldBox } from "./userForm";
import { formatDateTime } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 指定維護人員的維護範圍（企畫書 1.1.4-6）。
 *
 * 管理員指定後，系統以指定的範圍取代原有範圍，並鎖定該人員自行修改的權限
 * （WORKER.area_source 由 self 變為 admin，並記錄 area_set_by / area_set_at）。
 */
export default function AdminWorkersPage() {
  const [target, setTarget] = useState<Worker | null>(null);
  const workers = useAsync(() => listWorkers(), []);
  const zipcodes = useAsync(() => listZipcodes(), []);
  const action = useAction();

  return (
    <>
      <PageHeader
        title="維護人員範圍"
        description="當部分地區維護人力不足時，可直接指定維護人員的服務範圍；指定後該人員無法自行變更。"
      />

      {action.error && <ErrorNote message={action.error} />}

      <Section title="維護人員" description="「手上件數」為尚未通過檢查的分派數，可作為分派工作時的負載參考。">
        <AsyncBlock state={workers} empty={<EmptyState title="目前沒有維護人員" />}>
          {(list) => (
            <TableWrap>
              <table className="table">
                <thead>
                  <tr>
                    <th>姓名</th>
                    <th>人員類型</th>
                    <th className="wrap">服務範圍</th>
                    <th>範圍來源</th>
                    <th>最後設定</th>
                    <th className="num">手上件數</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {list.map((worker) => (
                    <tr key={worker.user_id}>
                      <td>
                        {worker.name}
                        <span className="sub">{worker.email}</span>
                      </td>
                      <td className="small">{EMPLOYMENT_TYPE_LABEL[worker.employment_type]}</td>
                      <td className="wrap">
                        {worker.zipcodes.length ? (
                          <span className="flag-row">
                            {worker.zipcodes.map((z) => (
                              <span className="flag" key={z} style={{ background: "var(--accent-soft)", color: "var(--accent-text)" }}>
                                {z}
                              </span>
                            ))}
                          </span>
                        ) : (
                          <span className="muted small">尚未設定</span>
                        )}
                      </td>
                      <td>
                        {worker.area_source === "admin" ? (
                          <Pill tone="warn">已鎖定</Pill>
                        ) : (
                          <Pill>{AREA_SOURCE_LABEL.self}</Pill>
                        )}
                        {worker.area_set_by_name && <span className="sub">由 {worker.area_set_by_name} 指定</span>}
                      </td>
                      <td className="nowrap small muted">{formatDateTime(worker.area_set_at)}</td>
                      <td className="num">{worker.open_assignments}</td>
                      <td className="actions">
                        <div>
                          <button className="btn small" onClick={() => setTarget(worker)}>
                            指定範圍
                          </button>
                          {worker.area_source === "admin" && (
                            <button
                              className="btn small ghost"
                              disabled={action.busy}
                              onClick={() =>
                                action.run(() => unlockWorkerArea(worker.user_id)).then((ok) => ok && workers.reload())
                              }
                            >
                              解除鎖定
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
        title="各郵遞區號的人力配置"
        description={
          zipcodes.data && workers.data
            ? `共 ${zipcodes.data.length} 個郵遞區號，其中 ${
                zipcodes.data.filter((z) => !workers.data!.some((w) => w.zipcodes.includes(z.zipcode))).length
              } 個目前無人負責。`
            : undefined
        }
      >
        <AsyncBlock state={zipcodes}>
          {(list) => (
            <TableWrap>
              <table className="table">
                <thead>
                  <tr>
                    <th>郵遞區號</th>
                    <th>行政區</th>
                    <th className="num">路樹數</th>
                    <th className="num">負責人數</th>
                    <th className="wrap">負責的維護人員</th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((z) => {
                    const covering = (workers.data ?? []).filter((w) => w.zipcodes.includes(z.zipcode));
                    return (
                      <tr key={z.zipcode}>
                        <td>
                          <strong>{z.zipcode}</strong>
                        </td>
                        <td>{z.borough}</td>
                        <td className="num">{z.tree_count}</td>
                        <td className="num">
                          {covering.length === 0 ? <Pill tone="error">無人力</Pill> : <Pill tone="ok">{covering.length} 人</Pill>}
                        </td>
                        <td className="wrap small">
                          {covering.length ? (
                            covering.map((w, i) => (
                              <span key={w.user_id}>
                                {i > 0 && "、"}
                                {w.name}
                                {w.area_source === "admin" && <span className="muted">（指定）</span>}
                              </span>
                            ))
                          ) : (
                            <span className="muted">目前沒有維護人員負責這個區域</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </TableWrap>
          )}
        </AsyncBlock>
      </Section>

      {target && (
        <AreaModal
          worker={target}
          others={workers.data ?? []}
          onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            workers.reload();
          }}
        />
      )}
    </>
  );
}

function AreaModal({
  worker,
  others,
  onClose,
  onDone,
}: {
  worker: Worker;
  /** 其他維護人員，用來顯示各區目前的人力 */
  others: Worker[];
  onClose: () => void;
  onDone: () => void;
}) {
  const zipcodes = useAsync(() => listZipcodesGeo(), []);
  const [selected, setSelected] = useState<string[]>(worker.zipcodes);
  const action = useAction();

  useEffect(() => setSelected(worker.zipcodes), [worker]);

  // 各郵遞區號除了這位人員以外有幾人負責；地圖上以紅框標出無人負責的區域
  const coverage = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const w of others) {
      if (w.user_id === worker.user_id) continue;
      for (const z of w.zipcodes) counts[z] = (counts[z] ?? 0) + 1;
    }
    return counts;
  }, [others, worker.user_id]);

  return (
    <Modal title={`指定 ${worker.name} 的服務範圍`} onClose={onClose} width={920}>
      <InfoNote>
        指定後會以這裡勾選的範圍取代該人員原有的設定，並鎖定其自行修改的權限，直到管理員解除鎖定為止。
      </InfoNote>

      <AsyncBlock state={zipcodes}>
        {(list) => (
          <div className="form" style={{ marginTop: 14 }}>
            <FieldBox label="可服務的郵遞區號" required hint="人數為「其他」維護人員的負責人數；紅框代表目前沒有其他人負責。">
              <ZipcodeAreaPicker zipcodes={list} value={selected} onChange={setSelected} coverage={coverage} />
            </FieldBox>

            {action.error && <ErrorNote message={action.error} />}

            <div className="btn-row">
              <button
                className="btn primary"
                disabled={action.busy || selected.length === 0}
                onClick={() =>
                  action.run(() => updateWorkerArea(worker.user_id, { zipcodes: selected })).then((ok) => ok && onDone())
                }
              >
                {action.busy ? "儲存中…" : "指定並鎖定"}
              </button>
              <button type="button" className="btn" onClick={onClose}>
                取消
              </button>
            </div>
          </div>
        )}
      </AsyncBlock>
    </Modal>
  );
}
