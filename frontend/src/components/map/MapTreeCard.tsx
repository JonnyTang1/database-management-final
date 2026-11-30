import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import {
  TREE_HEALTH_LABEL,
  TREE_HEALTH_TONE,
  TREE_STATUS_LABEL,
  TREE_STATUS_TONE,
  type MapTree,
} from "../../api/types";
import { DetailList, Pill } from "../ui";

/** 地圖側欄中所選路樹的摘要。 */
export default function MapTreeCard({ tree, children }: { tree: MapTree; children?: ReactNode }) {
  return (
    <div className="map-tree-card">
      <div className="map-tree-card-head">
        <h2>
          <Link to={`/trees/${tree.tree_id}`}>路樹 #{tree.tree_id}</Link>
        </h2>
        {!tree.is_active && <Pill tone="error">已停用</Pill>}
      </div>
      <DetailList
        items={[
          { label: "樹種", value: tree.spc_common ?? <span className="muted">未登錄</span> },
          { label: "地址", value: `${tree.address}（${tree.zipcode}）` },
          {
            label: "狀態",
            value: (
              <span className="flag-row">
                <Pill tone={TREE_STATUS_TONE[tree.status]}>{TREE_STATUS_LABEL[tree.status]}</Pill>
                {tree.health && <Pill tone={TREE_HEALTH_TONE[tree.health]}>{TREE_HEALTH_LABEL[tree.health]}</Pill>}
              </span>
            ),
          },
          {
            label: "認養",
            value: tree.is_adopted ? "認養中" : tree.adoption_open && tree.status === "Alive" ? "開放認養" : "未開放",
          },
          { label: "待處理案件", value: tree.open_ticket_count },
        ]}
      />
      {children}
    </div>
  );
}

/** 由完整的 Tree 取出地圖需要的欄位。 */
export function toMapTree(t: MapTree): MapTree {
  return {
    tree_id: t.tree_id,
    latitude: Number(t.latitude),
    longitude: Number(t.longitude),
    spc_common: t.spc_common,
    address: t.address,
    zipcode: t.zipcode,
    status: t.status,
    health: t.health,
    adoption_open: t.adoption_open,
    is_active: t.is_active,
    is_adopted: t.is_adopted,
    open_ticket_count: t.open_ticket_count,
  };
}
