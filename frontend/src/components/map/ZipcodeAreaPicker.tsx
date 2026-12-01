import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";

import type { ZipcodeGeo } from "../../api/types";
import { Segmented } from "../ui";
import { MAP_COLORS } from "./colors";

/** 縮放到這個等級以上才常駐顯示郵遞區號標籤，避免全市檢視時文字重疊。 */
const LABEL_ZOOM = 12;

type View = "map" | "list";

/**
 * 以地圖或清單選取維護範圍（郵遞區號）。
 *
 * 資料庫沒有郵遞區號的邊界資料，地圖上以「該區路樹的平均位置」畫出可點選的圓點，
 * 圓點大小依路樹數量調整。（路樹分布的外框受零星座標影響很大，容易誤導，因此不畫出來。）
 * 沒有路樹的郵遞區號無法定位，列在地圖下方以勾選方式選取。
 */
export default function ZipcodeAreaPicker({
  zipcodes,
  value,
  onChange,
  disabled,
  coverage,
}: {
  zipcodes: ZipcodeGeo[];
  value: string[];
  onChange: (value: string[]) => void;
  disabled?: boolean;
  /** 各郵遞區號目前有幾位維護人員負責（管理員指定範圍時參考人力配置） */
  coverage?: Record<string, number>;
}) {
  const [view, setView] = useState<View>("map");
  const selected = useMemo(() => new Set(value), [value]);
  const located = zipcodes.filter((z) => z.center_lat !== null && z.center_lng !== null);
  const unlocated = zipcodes.filter((z) => z.center_lat === null || z.center_lng === null);
  const boroughs = useMemo(() => [...new Set(zipcodes.map((z) => z.borough))].sort(), [zipcodes]);

  function toggle(zipcode: string) {
    if (disabled) return;
    onChange(selected.has(zipcode) ? value.filter((z) => z !== zipcode) : [...value, zipcode]);
  }

  /** 整個行政區一起選取；已全部選取時改為全部取消。 */
  function toggleBorough(borough: string) {
    const codes = zipcodes.filter((z) => z.borough === borough).map((z) => z.zipcode);
    const all = codes.every((c) => selected.has(c));
    onChange(all ? value.filter((z) => !codes.includes(z)) : [...new Set([...value, ...codes])]);
  }

  return (
    <div className="zip-picker">
      <div className="zip-picker-bar">
        <Segmented<View>
          value={view}
          onChange={setView}
          options={[
            { value: "map", label: "地圖" },
            { value: "list", label: "清單" },
          ]}
        />
        {!disabled && (
          <div className="inline small">
            <span className="muted">依行政區：</span>
            {boroughs.map((b) => {
              const codes = zipcodes.filter((z) => z.borough === b);
              const all = codes.every((z) => selected.has(z.zipcode));
              return (
                <button key={b} type="button" className={`btn small${all ? " primary" : ""}`} onClick={() => toggleBorough(b)}>
                  {b}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {view === "map" ? (
        <>
          <div className={`map-frame zip-map${disabled ? "" : " crosshair"}`}>
            <MapContainer className="map" center={[40.73, -73.94]} zoom={11} maxZoom={18} preferCanvas={false}>
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <FitToZipcodes zipcodes={located} />
              <ZipcodeLayer
                zipcodes={located}
                selected={selected}
                onToggle={toggle}
                disabled={disabled}
                coverage={coverage}
              />
            </MapContainer>
            <ul className="map-legend">
              <li>
                <span className="dot" style={{ borderColor: MAP_COLORS.green, background: MAP_COLORS.green }} />
                已選取
              </li>
              <li>
                <span className="dot" style={{ borderColor: MAP_COLORS.gray, background: "transparent" }} />
                未選取
              </li>
              {coverage && (
                <li>
                  <span className="dot" style={{ borderColor: MAP_COLORS.red, background: "transparent" }} />
                  目前無人負責
                </li>
              )}
            </ul>
          </div>
          <p className="muted small" style={{ marginTop: 6 }}>
            {disabled ? "範圍已鎖定，地圖僅供檢視。" : "點選圓點加入或移除該郵遞區號；圓點位置為該區路樹的平均位置。"}
          </p>
          {unlocated.length > 0 && (
            <div className="zip-unlocated">
              <span className="muted small">以下郵遞區號目前沒有路樹、無法在地圖上定位：</span>
              <div className="check-grid">
                {unlocated.map((z) => (
                  <ZipCheck key={z.zipcode} z={z} on={selected.has(z.zipcode)} disabled={disabled} onToggle={toggle} coverage={coverage} />
                ))}
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="check-grid">
          {zipcodes.map((z) => (
            <ZipCheck key={z.zipcode} z={z} on={selected.has(z.zipcode)} disabled={disabled} onToggle={toggle} coverage={coverage} />
          ))}
        </div>
      )}

      <div className="zip-selected small">
        <strong>已選取 {value.length} 個：</strong>
        {value.length === 0 ? (
          <span className="muted">尚未選取</span>
        ) : (
          [...value].sort().map((z) => (
            <span key={z} className="flag">
              {z}
              {!disabled && (
                <button type="button" aria-label={`移除 ${z}`} onClick={() => toggle(z)}>
                  ×
                </button>
              )}
            </span>
          ))
        )}
      </div>
    </div>
  );
}

function ZipCheck({
  z,
  on,
  disabled,
  onToggle,
  coverage,
}: {
  z: ZipcodeGeo;
  on: boolean;
  disabled?: boolean;
  onToggle: (zipcode: string) => void;
  coverage?: Record<string, number>;
}) {
  return (
    <label className={`check-card${on ? " on" : ""}`}>
      <input type="checkbox" checked={on} disabled={disabled} onChange={() => onToggle(z.zipcode)} />
      <span>
        <strong>{z.zipcode}</strong>
        <span className="muted small" style={{ display: "block" }}>
          {z.borough} · {z.tree_count} 棵{coverage && ` · ${coverage[z.zipcode] ?? 0} 人負責`}
        </span>
      </span>
    </label>
  );
}

/** 第一次載入時把視野調整到涵蓋所有郵遞區號。 */
function FitToZipcodes({ zipcodes }: { zipcodes: ZipcodeGeo[] }) {
  const map = useMap();
  const key = zipcodes.map((z) => z.zipcode).join(",");
  useEffect(() => {
    if (!zipcodes.length) return;
    const bounds = L.latLngBounds(zipcodes.map((z) => [z.center_lat!, z.center_lng!] as [number, number]));
    map.fitBounds(bounds.pad(0.15), { maxZoom: 14 });
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

function ZipcodeLayer({
  zipcodes,
  selected,
  onToggle,
  disabled,
  coverage,
}: {
  zipcodes: ZipcodeGeo[];
  selected: Set<string>;
  onToggle: (zipcode: string) => void;
  disabled?: boolean;
  coverage?: Record<string, number>;
}) {
  const map = useMap();
  const [zoom, setZoom] = useState(map.getZoom());
  useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  const maxTrees = Math.max(1, ...zipcodes.map((z) => z.tree_count));

  return (
    <>
      {zipcodes.map((z) => {
        const on = selected.has(z.zipcode);
        const uncovered = coverage && !coverage[z.zipcode];
        // 依路樹數量調整大小（8～18 px），方便辨識主要區域
        const radius = 8 + 10 * Math.sqrt(z.tree_count / maxTrees);
        return (
          <CircleMarker
            key={`${z.zipcode}-${on}-${zoom >= LABEL_ZOOM}`}
            center={[z.center_lat!, z.center_lng!]}
            radius={radius}
            pathOptions={{
              color: on ? MAP_COLORS.green : uncovered ? MAP_COLORS.red : MAP_COLORS.gray,
              fillColor: on ? MAP_COLORS.green : "#ffffff",
              fillOpacity: on ? 0.75 : 0.55,
              weight: 2,
            }}
            eventHandlers={{
              click: (e) => {
                L.DomEvent.stopPropagation(e);
                onToggle(z.zipcode);
              },
            }}
            bubblingMouseEvents={false}
            interactive={!disabled}
          >
            <Tooltip direction="top" offset={[0, -radius]} permanent={zoom >= LABEL_ZOOM} className="zip-label">
              <strong>{z.zipcode}</strong>
              {zoom >= LABEL_ZOOM ? null : (
                <>
                  {" "}
                  {z.borough} · {z.tree_count} 棵
                  {coverage && ` · ${coverage[z.zipcode] ?? 0} 人負責`}
                  {!disabled && <div className="muted">{on ? "點一下移除" : "點一下加入"}</div>}
                </>
              )}
            </Tooltip>
          </CircleMarker>
        );
      })}
    </>
  );
}
