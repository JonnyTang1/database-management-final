import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { applyAdoption, listSpecies, listTrees, listZipcodes, type TreeQuery } from "../../api/endpoints";
import {
  TREE_HEALTH_LABEL,
  TREE_HEALTH_TONE,
  TREE_STATUS_LABEL,
  TREE_STATUS_TONE,
  type MapTree,
  type TreeHealth,
  type TreeStatus,
} from "../../api/types";
import { useAuth } from "../../auth";
import ReportTicketModal from "../../components/ReportTicketModal";
import MapSearch from "../../components/map/MapSearch";
import MapTreeCard from "../../components/map/MapTreeCard";
import TreeMap, { type FocusTarget, type MarkerStyle } from "../../components/map/TreeMap";
import { MAP_COLORS } from "../../components/map/colors";
import { mapStatusText, useTreesInView } from "../../components/map/useTreesInView";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  Pager,
  PageHeader,
  Pill,
  Segmented,
  SuccessNote,
  TableWrap,
  Toolbar,
  TreeFlags,
} from "../../components/ui";
import { useAction, useAsync, useDebounced } from "../../lib/hooks";

const PAGE_SIZE = 15;

type View = "map" | "list";

export default function TreeListPage() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get("view") === "list" ? "list" : "map";
  const [search, setSearch] = useState("");
  const [zipcode, setZipcode] = useState("");
  const [spcCommon, setSpcCommon] = useState("");
  const [status, setStatus] = useState("");
  const [health, setHealth] = useState("");
  const [adoptable, setAdoptable] = useState(["1", "true"].includes(params.get("adoptable") ?? ""));
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebounced(search);

  const zipcodes = useAsync(() => listZipcodes(), []);
  const species = useAsync(() => listSpecies(), []);
  const trees = useAsync(
    () =>
      listTrees({
        search: debouncedSearch,
        zipcode,
        spc_common: spcCommon,
        status,
        health,
        adoptable: adoptable || undefined,
        page,
        page_size: PAGE_SIZE,
      }),
    [debouncedSearch, zipcode, spcCommon, status, health, adoptable, page],
  );

  /** 改條件時回到第一頁，否則會停在不存在的頁數。 */
  function change<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setPage(1);
    };
  }

  return (
    <>
      <PageHeader
        title="路樹查詢"
        description="查詢每棵路樹的基本資料、健康狀態與認養情形。在地圖上點選路樹即可申請認養或回報問題，或點選編號查看案件紀錄。"
      />

      <Toolbar>
        <Segmented<View>
          value={view}
          onChange={(value) => {
            const next = new URLSearchParams(params);
            if (value === "list") next.set("view", "list");
            else next.delete("view");
            setParams(next, { replace: true });
          }}
          options={[
            { value: "map", label: "地圖" },
            { value: "list", label: "列表" },
          ]}
        />
        <Field label="關鍵字">
          <input
            type="search"
            value={search}
            placeholder="路樹編號、地址或樹種"
            onChange={(e) => change(setSearch)(e.target.value)}
            style={{ minWidth: 220 }}
          />
        </Field>

        <Field label="郵遞區號">
          <select value={zipcode} onChange={(e) => change(setZipcode)(e.target.value)}>
            <option value="">全部</option>
            {(zipcodes.data ?? []).map((z) => (
              <option key={z.zipcode} value={z.zipcode}>
                {z.zipcode}（{z.borough}）
              </option>
            ))}
          </select>
        </Field>

        <Field label="樹種">
          <select value={spcCommon} onChange={(e) => change(setSpcCommon)(e.target.value)}>
            <option value="">全部</option>
            {(species.data ?? []).map((s) => (
              <option key={s.spc_common} value={s.spc_common}>
                {s.spc_common}
              </option>
            ))}
          </select>
        </Field>

        <Field label="狀態">
          <select value={status} onChange={(e) => change(setStatus)(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(TREE_STATUS_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>

        <Field label="健康">
          <select value={health} onChange={(e) => change(setHealth)(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(TREE_HEALTH_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>

        <label className="check">
          <input type="checkbox" checked={adoptable} onChange={(e) => change(setAdoptable)(e.target.checked)} />
          只看可申請認養
        </label>
      </Toolbar>

      {view === "map" ? (
        <TreeMapView
          filters={{
            search: debouncedSearch,
            zipcode,
            spc_common: spcCommon,
            status,
            health,
            adoptable: adoptable || undefined,
          }}
        />
      ) : (
      <AsyncBlock state={trees} empty={<EmptyState title="沒有符合條件的路樹" hint="試著放寬篩選條件或改用其他關鍵字。" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的路樹" hint="試著放寬篩選條件或改用其他關鍵字。" />
          ) : (
            <>
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>編號</th>
                      <th>地址</th>
                      <th>樹種</th>
                      <th>狀態</th>
                      <th>健康</th>
                      <th>問題</th>
                      <th>認養</th>
                      <th className="num">待處理案件</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((tree) => (
                      <tr key={tree.tree_id}>
                        <td className="num">
                          <Link to={`/trees/${tree.tree_id}`}>#{tree.tree_id}</Link>
                        </td>
                        <td className="wrap">
                          {tree.address}
                          <span className="sub">
                            {tree.zipcode} {tree.borough}
                          </span>
                        </td>
                        <td>{tree.spc_common ?? <span className="muted">未登錄</span>}</td>
                        <td>
                          <Pill tone={TREE_STATUS_TONE[tree.status as TreeStatus]}>{TREE_STATUS_LABEL[tree.status]}</Pill>
                        </td>
                        <td>
                          {tree.health ? (
                            <Pill tone={TREE_HEALTH_TONE[tree.health as TreeHealth]}>{TREE_HEALTH_LABEL[tree.health]}</Pill>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          <TreeFlags tree={tree} />
                        </td>
                        <td>
                          {tree.is_adopted ? (
                            <Pill tone="ok">{tree.adopter_name}</Pill>
                          ) : tree.adoption_open && tree.status === "Alive" ? (
                            <Pill tone="info">開放認養</Pill>
                          ) : (
                            <span className="muted small">未開放</span>
                          )}
                        </td>
                        <td className="num">{tree.open_ticket_count || <span className="muted">0</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>
      )}
    </>
  );
}

function canAdopt(t: MapTree) {
  return t.is_active && t.adoption_open && !t.is_adopted && t.status === "Alive";
}

function markerStyle(t: MapTree): MarkerStyle {
  if (canAdopt(t)) return { color: MAP_COLORS.green };
  if (t.is_adopted) return { color: MAP_COLORS.blue };
  return { color: MAP_COLORS.gray, fill: "transparent" };
}

const LEGEND = [
  { label: "開放認養", color: MAP_COLORS.green },
  { label: "已有認養人", color: MAP_COLORS.blue },
  { label: "未開放認養", color: MAP_COLORS.gray, hollow: true },
];

/** 地圖檢索：依可視範圍載入符合篩選條件的路樹，點選後可直接申請認養。 */
function TreeMapView({ filters }: { filters: Omit<TreeQuery, "page" | "page_size"> }) {
  const { user } = useAuth();
  const stableFilters = useMemo(() => filters, [JSON.stringify(filters)]); // eslint-disable-line react-hooks/exhaustive-deps
  const map = useTreesInView(stableFilters);
  const [selected, setSelected] = useState<MapTree | null>(null);
  const [focus, setFocus] = useState<FocusTarget | null>(null);
  const [applied, setApplied] = useState<Set<number>>(new Set());
  const [reporting, setReporting] = useState<MapTree | null>(null);
  const apply = useAction();

  // 地圖重新載入後用最新資料顯示所選路樹（例如認養狀態改變）
  const current = selected ? (map.trees.find((t) => t.tree_id === selected.tree_id) ?? selected) : null;

  function select(t: MapTree, fly = false) {
    setSelected(t);
    apply.reset();
    if (fly) setFocus({ lat: Number(t.latitude), lng: Number(t.longitude), key: Date.now() });
  }

  return (
    <div className="map-layout">
      <TreeMap
        trees={map.trees}
        selectedId={current?.tree_id}
        onSelectTree={(t) => select(t)}
        styleFor={markerStyle}
        onViewChange={map.onViewChange}
        focus={focus}
        legend={filters.adoptable ? LEGEND.slice(0, 1) : LEGEND}
        overlay={mapStatusText(map)}
      />
      <div className="map-side">
        <MapSearch
          filters={filters}
          onPickTree={(t) => select({ ...t, latitude: Number(t.latitude), longitude: Number(t.longitude) }, true)}
          onPickPlace={(p) => setFocus({ lat: p.lat, lng: p.lng, zoom: 18, key: Date.now() })}
        />
        {current ? (
          <div className="panel">
            <MapTreeCard tree={current}>
              <div className="btn-row" style={{ marginTop: 12 }}>
                {canAdopt(current) &&
                  (!user ? (
                    <Link className="btn primary" to={`/login?next=${encodeURIComponent("/trees")}`}>
                      登入後申請認養
                    </Link>
                  ) : applied.has(current.tree_id) ? null : (
                    <button
                      className="btn primary"
                      disabled={apply.busy}
                      onClick={async () => {
                        const ok = await apply.run(
                          () => applyAdoption({ tree_id: current.tree_id }),
                          "認養申請已送出，請等待管理員審核。",
                        );
                        if (ok) setApplied((s) => new Set(s).add(current.tree_id));
                      }}
                    >
                      {apply.busy ? "送出中…" : "申請認養"}
                    </button>
                  ))}
                {current.is_active && (
                  <button className="btn" onClick={() => setReporting(current)}>
                    回報問題
                  </button>
                )}
                <Link className="btn" to={`/trees/${current.tree_id}`}>
                  詳細資料
                </Link>
              </div>
              {apply.error && <ErrorNote message={apply.error} />}
              {apply.done && <SuccessNote message={apply.done} />}
            </MapTreeCard>
          </div>
        ) : (
          <EmptyState title="尚未選擇路樹" hint="在地圖上點選路樹標記，或搜尋路樹編號、地址、地點，即可申請認養或回報問題。" />
        )}
      </div>
      {reporting && (
        <ReportTicketModal
          tree={reporting}
          onClose={() => setReporting(null)}
          // 更新地圖上的待處理案件數
          onDone={() => map.reload()}
        />
      )}
    </div>
  );
}
