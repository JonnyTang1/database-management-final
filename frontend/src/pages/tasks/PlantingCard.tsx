import { Link } from "react-router-dom";

import { WISH_STATUS_LABEL, WISH_STATUS_TONE, type Wish } from "../../api/types";
import { Panel, Pill } from "../../components/ui";
import { formatDate } from "../../lib/format";

/** 待辦工作中的種植工作（管理員核准並指派給維護人員的種樹許願）。 */
export default function PlantingCard({ wish, onPlant }: { wish: Wish; onPlant: () => void }) {
  return (
    <Panel>
      <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <div className="inline">
            <strong>種植 · 許願 #{wish.wish_id}</strong>
            <span>{wish.wished_species}</span>
            <Pill tone="info">種植工作</Pill>
            <Pill tone={WISH_STATUS_TONE[wish.status]}>{WISH_STATUS_LABEL[wish.status]}</Pill>
          </div>
          <p className="muted small" style={{ marginTop: 4 }}>
            {wish.address} · 座標 {wish.lat.toFixed(5)}, {wish.lng.toFixed(5)}
            {wish.zipcode && ` · ${wish.zipcode}`}
          </p>
        </div>
        <div className="inline">
          {wish.status === "approved" ? (
            <button className="btn primary small" onClick={onPlant}>
              回報已完成種植
            </button>
          ) : (
            wish.new_tree_id && (
              <Link className="btn small" to={`/trees/${wish.new_tree_id}`}>
                查看路樹 #{wish.new_tree_id}
              </Link>
            )
          )}
        </div>
      </div>
      <div className="inline small muted" style={{ marginTop: 8 }}>
        <span>提出人：{wish.requester_name}</span>
        <span>·</span>
        <span>{formatDate(wish.created_at)} 提出</span>
        <span>·</span>
        <span>
          {formatDate(wish.reviewed_at)} 核准{wish.reviewed_by_name && `（${wish.reviewed_by_name}）`}
        </span>
      </div>
    </Panel>
  );
}
