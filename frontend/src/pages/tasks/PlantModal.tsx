import { useState, type FormEvent } from "react";

import { listZipcodes, plantWish } from "../../api/endpoints";
import type { Wish } from "../../api/types";
import { ErrorNote, Field, InfoNote, Modal } from "../../components/ui";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 回報種植完成（企畫書 1.1.3-4）。
 *
 * 完成種植時需要建立一棵新的路樹：TREES.tree_id 沿用原始資料集的編號、
 * 不自動遞增，所以由維護人員輸入掛牌編號，後端再把 new_tree_id 寫回許願。
 */
export default function PlantModal({ wish, onClose, onDone }: { wish: Wish; onClose: () => void; onDone: () => void }) {
  const zipcodes = useAsync(() => listZipcodes(), []);
  const [treeId, setTreeId] = useState("");
  const [zipcode, setZipcode] = useState(wish.zipcode ?? "");
  const [address, setAddress] = useState(wish.address);
  const [latitude, setLatitude] = useState(String(wish.lat));
  const [longitude, setLongitude] = useState(String(wish.lng));
  const action = useAction();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      plantWish(wish.wish_id, {
        tree_id: Number(treeId),
        zipcode,
        address: address.trim(),
        latitude: Number(latitude),
        longitude: Number(longitude),
      }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={`回報種植完成 — 許願 #${wish.wish_id}`} onClose={onClose}>
      <InfoNote>
        送出後系統會以下列資料建立一棵新的路樹（樹種為 {wish.wished_species}、狀態為存活、開放認養），
        並把許願狀態更新為「已種植」。
      </InfoNote>

      <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
        <Field label="新路樹編號" required hint="請輸入現場掛牌的路樹編號；編號不可與既有路樹重複。">
          <input
            type="number"
            value={treeId}
            placeholder="例如 210442"
            onChange={(e) => setTreeId(e.target.value)}
            required
          />
        </Field>

        <Field label="郵遞區號" required>
          <select value={zipcode} onChange={(e) => setZipcode(e.target.value)} required>
            <option value="">請選擇</option>
            {(zipcodes.data ?? []).map((z) => (
              <option key={z.zipcode} value={z.zipcode}>
                {z.zipcode}（{z.borough}）
              </option>
            ))}
          </select>
        </Field>

        <Field label="實際種植地址" required hint="實際位置可能與許願地點略有差異，請填寫現場位置。">
          <input type="text" value={address} maxLength={150} onChange={(e) => setAddress(e.target.value)} required />
        </Field>

        <div className="field-row">
          <Field label="緯度" required>
            <input type="number" step="0.000001" value={latitude} onChange={(e) => setLatitude(e.target.value)} required />
          </Field>
          <Field label="經度" required>
            <input type="number" step="0.000001" value={longitude} onChange={(e) => setLongitude(e.target.value)} required />
          </Field>
        </div>

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "送出中…" : "確認完成種植"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
