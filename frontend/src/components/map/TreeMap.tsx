import "leaflet/dist/leaflet.css";

import L, { type LatLngExpression } from "leaflet";
import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { CircleMarker, MapContainer, Marker, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";

import type { MapTree } from "../../api/types";

/** 紐約市（資料集範圍）預設中心點。 */
export const DEFAULT_CENTER: [number, number] = [40.758, -73.9855];
export const DEFAULT_ZOOM = 16;
const VIEW_KEY = "treeMap.view";

export interface MapView {
  /** south,west,north,east */
  bbox: string;
  zoom: number;
  center: { lat: number; lng: number };
}

export interface FocusTarget {
  lat: number;
  lng: number;
  zoom?: number;
  /** 每次要求移動都換一個新值，即使座標相同也會重新移動 */
  key: number;
}

export interface MarkerStyle {
  color: string;
  fill?: string;
  radius?: number;
  dashed?: boolean;
}

export interface LegendItem {
  label: string;
  color: string;
  hollow?: boolean;
}

interface Props {
  trees: MapTree[];
  selectedId?: number | null;
  onSelectTree?: (tree: MapTree) => void;
  styleFor: (tree: MapTree) => MarkerStyle;
  onViewChange?: (view: MapView) => void;
  onMapClick?: (lat: number, lng: number) => void;
  focus?: FocusTarget | null;
  /** 使用者在地圖上選取的位置（新增路樹 / 許願），可拖曳調整 */
  pick?: { lat: number; lng: number } | null;
  onPickMove?: (lat: number, lng: number) => void;
  legend?: LegendItem[];
  /** 地圖上方的提示文字（例如「請放大地圖」） */
  overlay?: ReactNode;
  children?: ReactNode;
  crosshair?: boolean;
  /** 初始中心點；未指定時沿用上次瀏覽的位置 */
  initialCenter?: { lat: number; lng: number } | null;
  initialZoom?: number;
  /** 是否記住瀏覽位置供下次開啟（對話框內的小地圖不需要） */
  persistView?: boolean;
  /** 較矮的地圖（對話框內使用） */
  compact?: boolean;
}

function loadView(): { center: LatLngExpression; zoom: number } {
  try {
    const raw = localStorage.getItem(VIEW_KEY);
    if (raw) {
      const v = JSON.parse(raw) as { lat: number; lng: number; zoom: number };
      if (Number.isFinite(v.lat) && Number.isFinite(v.lng) && Number.isFinite(v.zoom)) {
        return { center: [v.lat, v.lng], zoom: v.zoom };
      }
    }
  } catch {
    /* 無法使用 localStorage 時用預設值 */
  }
  return { center: DEFAULT_CENTER, zoom: DEFAULT_ZOOM };
}

function currentView(map: L.Map): MapView {
  const b = map.getBounds();
  const c = map.getCenter();
  const f = (n: number) => n.toFixed(5);
  return {
    bbox: [f(b.getSouth()), f(b.getWest()), f(b.getNorth()), f(b.getEast())].join(","),
    zoom: map.getZoom(),
    center: { lat: c.lat, lng: c.lng },
  };
}

function ViewWatcher({
  onViewChange,
  onMapClick,
  persistView,
}: Pick<Props, "onViewChange" | "onMapClick" | "persistView">) {
  const map = useMapEvents({
    moveend() {
      const v = currentView(map);
      onViewChange?.(v);
      if (!persistView) return;
      try {
        localStorage.setItem(VIEW_KEY, JSON.stringify({ ...v.center, zoom: v.zoom }));
      } catch {
        /* ignore */
      }
    },
    click(e) {
      onMapClick?.(e.latlng.lat, e.latlng.lng);
    },
  });
  useEffect(() => {
    onViewChange?.(currentView(map));
    // 只在掛載時回報一次初始範圍
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map]);
  return null;
}

function FlyTo({ focus }: { focus?: FocusTarget | null }) {
  const map = useMap();
  useEffect(() => {
    if (!focus) return;
    map.flyTo([focus.lat, focus.lng], Math.max(focus.zoom ?? 18, map.getZoom()), { duration: 0.6 });
  }, [focus?.key]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

function LocateButton() {
  const map = useMap();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (ref.current) L.DomEvent.disableClickPropagation(ref.current);
  }, []);
  if (!("geolocation" in navigator)) return null;
  return (
    <div ref={ref} className="leaflet-top leaflet-left map-locate">
      <div className="leaflet-control leaflet-bar">
        <a
          href="#"
          role="button"
          title="移到我的位置"
          aria-label="移到我的位置"
          onClick={(e) => {
            e.preventDefault();
            navigator.geolocation.getCurrentPosition(
              (pos) => map.flyTo([pos.coords.latitude, pos.coords.longitude], 18),
              () => alert("無法取得目前位置"),
              { enableHighAccuracy: true, timeout: 10000 },
            );
          }}
        >
          ◎
        </a>
      </div>
    </div>
  );
}

const pickIcon = L.divIcon({
  className: "map-pick-icon",
  html: '<span class="map-pick-pin"></span>',
  iconSize: [28, 28],
  iconAnchor: [14, 28],
});

/** 顯示路樹的共用地圖：以 canvas 繪製大量標記，並回報可視範圍供分區載入。 */
export default function TreeMap({
  trees,
  selectedId,
  onSelectTree,
  styleFor,
  onViewChange,
  onMapClick,
  focus,
  pick,
  onPickMove,
  legend,
  overlay,
  children,
  crosshair,
  initialCenter,
  initialZoom = 18,
  persistView = true,
  compact,
}: Props) {
  const initial = useMemo(
    () =>
      initialCenter ? { center: [initialCenter.lat, initialCenter.lng] as LatLngExpression, zoom: initialZoom } : loadView(),
    [], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const renderer = useMemo(() => L.canvas({ padding: 0.3 }), []);
  const selected = trees.find((t) => t.tree_id === selectedId);

  return (
    <div className={`map-frame${crosshair ? " crosshair" : ""}${compact ? " compact" : ""}`}>
      <MapContainer center={initial.center} zoom={initial.zoom} renderer={renderer} className="map" maxZoom={19}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
        />
        <ViewWatcher onViewChange={onViewChange} onMapClick={onMapClick} persistView={persistView} />
        <FlyTo focus={focus} />
        <LocateButton />
        {trees.map((t) => {
          const s = styleFor(t);
          return (
            <CircleMarker
              key={t.tree_id}
              center={[t.latitude, t.longitude]}
              radius={s.radius ?? 6}
              pathOptions={{
                color: s.color,
                fillColor: s.fill ?? s.color,
                fillOpacity: s.fill === "transparent" ? 0 : 0.75,
                weight: 1.5,
                dashArray: s.dashed ? "3 3" : undefined,
              }}
              eventHandlers={{
                click: (e) => {
                  L.DomEvent.stopPropagation(e);
                  onSelectTree?.(t);
                },
              }}
            >
              <Tooltip direction="top" offset={[0, -4]}>
                #{t.tree_id} {t.spc_common ?? "未登錄樹種"}
                <br />
                {t.address}
              </Tooltip>
            </CircleMarker>
          );
        })}
        {selected && (
          <CircleMarker
            center={[selected.latitude, selected.longitude]}
            radius={11}
            interactive={false}
            pathOptions={{ color: "#1f5fb0", weight: 3, fillOpacity: 0 }}
          />
        )}
        {pick && (
          <Marker
            position={[pick.lat, pick.lng]}
            icon={pickIcon}
            draggable={Boolean(onPickMove)}
            eventHandlers={{
              dragend: (e) => {
                const ll = (e.target as L.Marker).getLatLng();
                onPickMove?.(ll.lat, ll.lng);
              },
            }}
          />
        )}
        {children}
      </MapContainer>
      {overlay && <div className="map-overlay">{overlay}</div>}
      {legend && legend.length > 0 && (
        <ul className="map-legend">
          {legend.map((item) => (
            <li key={item.label}>
              <span
                className="dot"
                style={{ borderColor: item.color, background: item.hollow ? "transparent" : item.color }}
              />
              {item.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
