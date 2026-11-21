import { useEffect, useState } from "react";

import { getMyArea, listZipcodes, updateMyArea } from "../../api/endpoints";
import { AREA_SOURCE_LABEL, EMPLOYMENT_TYPE_LABEL } from "../../api/types";
import {
  AsyncBlock,
  DetailList,
  ErrorNote,
  Panel,
  PageHeader,
  Section,
  SuccessNote,
} from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 設定維護範圍（企畫書 1.1.3-1）。
 *
 * area_source = admin 時表示管理員已指定範圍，此時鎖定自行修改的功能；
 * 後端同樣會擋下修改請求，前端的鎖定只是提前把狀態說清楚。
 */
export default function WorkerAreaPage() {
  const area = useAsync(() => getMyArea(), []);
  const zipcodes = useAsync(() => listZipcodes(), []);
  const action = useAction();
  const [selected, setSelected] = useState<string[]>([]);

  useEffect(() => {
    if (area.data) setSelected(area.data.zipcodes);
  }, [area.data]);

  const locked = area.data?.area_source === "admin";
  const changed =
    area.data !== null && JSON.stringify([...selected].sort()) !== JSON.stringify([...(area.data?.zipcodes ?? [])].sort());

  function toggle(zipcode: string) {
    setSelected((prev) => (prev.includes(zipcode) ? prev.filter((z) => z !== zipcode) : [...prev, zipcode]));
  }

  return (
    <>
      <PageHeader
        title="維護範圍"
        description="設定可提供服務的郵遞區號。管理員分派案件時會以這裡的設定為依據。"
      />

      <AsyncBlock state={area}>
        {(worker) => (
          <div className="split">
            <div>
              <Section
                title="可服務的郵遞區號"
                description={locked ? undefined : "勾選後按下「儲存」才會生效。"}
                actions={
                  !locked && (
                    <div className="btn-row">
                      <button className="btn" disabled={!changed} onClick={() => setSelected(worker.zipcodes)}>
                        還原
                      </button>
                      <button
                        className="btn primary"
                        disabled={!changed || action.busy}
                        onClick={() =>
                          action
                            .run(() => updateMyArea({ zipcodes: selected }), "維護範圍已更新。")
                            .then((ok) => ok && area.reload())
                        }
                      >
                        {action.busy ? "儲存中…" : "儲存"}
                      </button>
                    </div>
                  )
                }
              >
                {locked && (
                  <div className="note note-warn" style={{ marginBottom: 12 }}>
                    服務範圍已由管理員 {worker.area_set_by_name ?? "—"} 指定，無法自行變更。若需要調整請與管理員聯繫。
                  </div>
                )}

                {action.error && <ErrorNote message={action.error} />}
                {action.done && <SuccessNote message={action.done} />}

                <AsyncBlock state={zipcodes}>
                  {(list) => (
                    <div className="check-grid">
                      {list.map((z) => {
                        const on = selected.includes(z.zipcode);
                        return (
                          <label key={z.zipcode} className={`check-card${on ? " on" : ""}`}>
                            <input type="checkbox" checked={on} disabled={locked} onChange={() => toggle(z.zipcode)} />
                            <span>
                              <strong>{z.zipcode}</strong>
                              <span className="sub muted small" style={{ display: "block" }}>
                                {z.borough} · {z.tree_count} 棵
                              </span>
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                </AsyncBlock>
              </Section>
            </div>

            <Panel className="sticky">
              <h2>我的資料</h2>
              <DetailList
                items={[
                  { label: "姓名", value: worker.name },
                  { label: "聘用類型", value: EMPLOYMENT_TYPE_LABEL[worker.employment_type] },
                  { label: "範圍來源", value: AREA_SOURCE_LABEL[worker.area_source] },
                  { label: "指定者", value: worker.area_set_by_name ?? "—" },
                  { label: "最後設定時間", value: formatDateTime(worker.area_set_at) },
                  { label: "目前未完成分派", value: `${worker.open_assignments} 件` },
                ]}
              />
            </Panel>
          </div>
        )}
      </AsyncBlock>
    </>
  );
}
