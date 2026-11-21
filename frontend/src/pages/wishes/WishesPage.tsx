import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { createWish, listSpecies, listWishes } from "../../api/endpoints";
import { ROOT_AGGRESSIVENESS_LABEL, WISH_STATUS_LABEL, WISH_STATUS_TONE } from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  Panel,
  PageHeader,
  Pill,
  Section,
  SuccessNote,
  TableWrap,
} from "../../components/ui";
import { formatDate } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 種樹許願（企畫書 1.1.2-6）。
 *
 * 與問題回報不同，許願的對象是「希望種植的地點」而不是既有樹木，
 * 且一律具名提出，因此沒有匿名選項。
 */
export default function WishesPage() {
  const [speciesName, setSpeciesName] = useState("");
  const [address, setAddress] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const action = useAction();

  const species = useAsync(() => listSpecies(), []);
  const wishes = useAsync(() => listWishes({ mine: true, page_size: 50 }), []);
  const selected = (species.data ?? []).find((s) => s.spc_common === speciesName);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(
      () =>
        createWish({
          wished_species: speciesName,
          address: address.trim(),
          lat: Number(lat),
          lng: Number(lng),
        }),
      "許願已送出，管理員審核通過後會安排維護人員種植。",
    );
    if (ok) {
      setAddress("");
      setLat("");
      setLng("");
      wishes.reload();
    }
  }

  return (
    <>
      <PageHeader
        title="種樹許願"
        description="針對希望增設路樹的地點提出種植申請。經管理員審核通過後，會指派維護人員前往種植。"
      />

      <div className="split">
        <div>
          <Section title="我的許願">
            <AsyncBlock
              state={wishes}
              empty={<EmptyState title="還沒有提出過種樹許願" hint="在右邊填寫希望種植的地點與樹種就可以提出。" />}
            >
              {(data) =>
                data.results.length === 0 ? (
                  <EmptyState title="還沒有提出過種樹許願" />
                ) : (
                  <TableWrap>
                    <table className="table">
                      <thead>
                        <tr>
                          <th>編號</th>
                          <th>希望地點</th>
                          <th>樹種</th>
                          <th>提出時間</th>
                          <th>狀態</th>
                          <th>種植進度</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.results.map((wish) => (
                          <tr key={wish.wish_id}>
                            <td className="num">#{wish.wish_id}</td>
                            <td className="wrap">
                              {wish.address}
                              <span className="sub">
                                {wish.lat.toFixed(5)}, {wish.lng.toFixed(5)}
                              </span>
                            </td>
                            <td>{wish.wished_species}</td>
                            <td className="nowrap">{formatDate(wish.created_at)}</td>
                            <td>
                              <Pill tone={WISH_STATUS_TONE[wish.status]}>{WISH_STATUS_LABEL[wish.status]}</Pill>
                            </td>
                            <td className="small">
                              {wish.status === "planted" && wish.new_tree_id ? (
                                <Link to={`/trees/${wish.new_tree_id}`}>已種植 · 路樹 #{wish.new_tree_id}</Link>
                              ) : wish.status === "approved" ? (
                                wish.worker_name ? (
                                  <span className="muted">已指派 {wish.worker_name}</span>
                                ) : (
                                  <span className="muted">等待指派人員</span>
                                )
                              ) : wish.status === "rejected" ? (
                                <span className="muted">未通過審核</span>
                              ) : (
                                <span className="muted">審核中</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </TableWrap>
                )
              }
            </AsyncBlock>
          </Section>
        </div>

        <Panel className="sticky">
          <h2>提出新的許願</h2>
          <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
            <Field label="希望種植的樹種" required>
              <select value={speciesName} onChange={(e) => setSpeciesName(e.target.value)} required>
                <option value="">請選擇</option>
                {(species.data ?? []).map((s) => (
                  <option key={s.spc_common} value={s.spc_common}>
                    {s.spc_common}
                  </option>
                ))}
              </select>
            </Field>

            {selected && (
              <div className="note note-info small">
                成樹高度 {selected.mature_height ? `${selected.mature_height} 公尺` : "未登錄"} · 根系侵略性{" "}
                {selected.root_aggressiveness ? ROOT_AGGRESSIVENESS_LABEL[selected.root_aggressiveness] : "未登錄"} ·{" "}
                {selected.near_wire_ok ? "可種於電線下方" : "不適合種於電線下方"}
              </div>
            )}

            <Field label="希望種植地址" required>
              <input
                type="text"
                value={address}
                maxLength={150}
                placeholder="例如：215 WEST 108 STREET"
                onChange={(e) => setAddress(e.target.value)}
                required
              />
            </Field>

            <div className="field-row">
              <Field label="緯度" required>
                <input
                  type="number"
                  step="0.000001"
                  value={lat}
                  placeholder="40.801500"
                  onChange={(e) => setLat(e.target.value)}
                  required
                />
              </Field>
              <Field label="經度" required>
                <input
                  type="number"
                  step="0.000001"
                  value={lng}
                  placeholder="-73.966500"
                  onChange={(e) => setLng(e.target.value)}
                  required
                />
              </Field>
            </div>

            {action.error && <ErrorNote message={action.error} />}
            {action.done && <SuccessNote message={action.done} />}

            <button className="btn primary" disabled={action.busy}>
              {action.busy ? "送出中…" : "送出許願"}
            </button>
          </form>
        </Panel>
      </div>
    </>
  );
}
