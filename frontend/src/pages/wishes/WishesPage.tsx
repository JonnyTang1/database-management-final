import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { CircleMarker, Tooltip } from "react-leaflet";
import { Link } from "react-router-dom";

import { createWish, listSpecies, listWishes, listWishesInBounds } from "../../api/endpoints";
import { distanceMeters, reverseGeocode } from "../../api/geocode";
import { ROOT_AGGRESSIVENESS_LABEL, WISH_STATUS_LABEL, WISH_STATUS_TONE, type MapWish } from "../../api/types";
import MapSearch from "../../components/map/MapSearch";
import TreeMap, { type FocusTarget } from "../../components/map/TreeMap";
import { MAP_COLORS } from "../../components/map/colors";
import { mapStatusText, useTreesInView } from "../../components/map/useTreesInView";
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
 * 且一律具名提出，因此沒有匿名選項。地點在地圖上點選（自動帶入座標與地址），
 * 並提醒附近是否已有路樹或其他人的許願。
 */

/** 與既有路樹或許願距離小於此值（公尺）時提醒。 */
const NEAR_METERS = 6;

const LEGEND = [
  { label: "既有路樹", color: MAP_COLORS.green },
  { label: "我的許願", color: MAP_COLORS.purple },
  { label: "其他人的許願", color: MAP_COLORS.yellow },
];

const fixed = (n: number) => n.toFixed(6);

export default function WishesPage() {
  const [speciesName, setSpeciesName] = useState("");
  const [address, setAddress] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const action = useAction();

  const species = useAsync(() => listSpecies(), []);
  const wishes = useAsync(() => listWishes({ mine: true, page_size: 50 }), []);
  const selected = (species.data ?? []).find((s) => s.spc_common === speciesName);

  // ---- 地圖
  const mapFilters = useMemo(() => ({}), []);
  const map = useTreesInView(mapFilters);
  const [focus, setFocus] = useState<FocusTarget | null>(null);
  const [mapWishes, setMapWishes] = useState<MapWish[]>([]);
  const [wishReload, setWishReload] = useState(0);
  const [locating, setLocating] = useState(false);
  const geoSeq = useRef(0);
  const bbox = map.view?.bbox;

  useEffect(() => {
    if (!bbox || map.tooFar) {
      setMapWishes([]);
      return;
    }
    let cancelled = false;
    listWishesInBounds(bbox)
      .then((rows) => !cancelled && setMapWishes(rows))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [bbox, map.tooFar, wishReload]);

  const pick = lat !== "" && lng !== "" && Number.isFinite(Number(lat)) && Number.isFinite(Number(lng))
    ? { lat: Number(lat), lng: Number(lng) }
    : null;

  /** 地圖點選 / 拖曳：帶入座標並反查地址（使用者可再修改）。 */
  function choose(la: number, ln: number) {
    setLat(fixed(la));
    setLng(fixed(ln));
    action.reset();
    const seq = ++geoSeq.current;
    setLocating(true);
    reverseGeocode(la, ln)
      .then((addr) => seq === geoSeq.current && addr && setAddress(addr.toUpperCase()))
      .catch(() => undefined)
      .finally(() => seq === geoSeq.current && setLocating(false));
  }

  const nearby = useMemo(() => {
    if (!pick) return null;
    const trees = map.trees.filter((t) => distanceMeters(pick, { lat: t.latitude, lng: t.longitude }) < NEAR_METERS);
    const ws = mapWishes.filter((w) => distanceMeters(pick, w) < NEAR_METERS);
    return { trees: trees.length, wishes: ws.length };
  }, [pick?.lat, pick?.lng, map.trees, mapWishes]); // eslint-disable-line react-hooks/exhaustive-deps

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
      setWishReload((k) => k + 1);
    }
  }

  return (
    <>
      <PageHeader
        title="種樹許願"
        description="針對希望增設路樹的地點提出種植申請。經管理員審核通過後，會指派維護人員前往種植。"
      />

      <div className="map-layout">
        <TreeMap
          trees={map.trees}
          styleFor={() => ({ color: MAP_COLORS.green, radius: 4 })}
          onViewChange={map.onViewChange}
          onMapClick={choose}
          pick={pick}
          onPickMove={choose}
          focus={focus}
          legend={LEGEND}
          overlay={mapStatusText(map)}
          crosshair
        >
          {mapWishes.map((w) => (
            <CircleMarker
              key={w.wish_id}
              center={[w.lat, w.lng]}
              radius={7}
              pathOptions={{
                color: w.mine ? MAP_COLORS.purple : MAP_COLORS.yellow,
                fillOpacity: 0.45,
                weight: 2,
                dashArray: "4 2",
              }}
            >
              <Tooltip direction="top">
                {w.mine ? "我的許願" : "許願"} #{w.wish_id}：{w.wished_species}（{WISH_STATUS_LABEL[w.status]}）
              </Tooltip>
            </CircleMarker>
          ))}
        </TreeMap>
        <div className="map-side">
          <MapSearch
            searchTrees={false}
            placeholder="搜尋地址或地點"
            onPickPlace={(p) => {
              setFocus({ lat: p.lat, lng: p.lng, zoom: 18, key: Date.now() });
              choose(p.lat, p.lng);
            }}
          />
        <Panel>
          <h2>提出新的許願</h2>
          {!pick && <p className="muted small" style={{ marginTop: 8 }}>先在地圖上點選希望種植的位置（可拖曳標記微調）。</p>}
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

            {nearby && (nearby.trees > 0 || nearby.wishes > 0) && (
              <div className="note note-warn small">
                此位置 {NEAR_METERS} 公尺內已有
                {nearby.trees > 0 && ` ${nearby.trees} 棵路樹`}
                {nearby.trees > 0 && nearby.wishes > 0 && "、"}
                {nearby.wishes > 0 && ` ${nearby.wishes} 筆進行中的許願`}，可能不易通過審核。
              </div>
            )}

            <Field label="希望種植地址" required hint={locating ? "依地圖位置查詢地址中…" : undefined}>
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
      </div>

          <Section title="我的許願">
            <AsyncBlock
              state={wishes}
              empty={<EmptyState title="還沒有提出過種樹許願" hint="在上方地圖點選希望種植的地點，再選擇樹種就可以提出。" />}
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
                              <button
                                type="button"
                                className="link"
                                title="在地圖上顯示"
                                onClick={() => setFocus({ lat: wish.lat, lng: wish.lng, key: Date.now() })}
                              >
                                {wish.address}
                              </button>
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
    </>
  );
}
