/**
 * 地點搜尋 / 反查地址：使用 OpenStreetMap Nominatim（由瀏覽器直接呼叫，不經後端）。
 * 依 Nominatim 使用規範，只在使用者主動搜尋或點選地圖時呼叫。
 */

const BASE = "https://nominatim.openstreetmap.org";
// 資料集為紐約市路樹，優先搜尋紐約市範圍（west,north,east,south）
const NYC_VIEWBOX = "-74.27,40.92,-73.68,40.49";

export interface Place {
  label: string;
  lat: number;
  lng: number;
}

interface NominatimResult {
  display_name: string;
  lat: string;
  lon: string;
  address?: Record<string, string>;
}

export async function searchPlaces(q: string, signal?: AbortSignal): Promise<Place[]> {
  const params = new URLSearchParams({
    q,
    format: "jsonv2",
    limit: "6",
    viewbox: NYC_VIEWBOX,
    bounded: "1",
    addressdetails: "0",
  });
  const res = await fetch(`${BASE}/search?${params}`, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(`地點搜尋失敗（HTTP ${res.status}）`);
  const rows = (await res.json()) as NominatimResult[];
  return rows.map((r) => ({ label: r.display_name, lat: Number(r.lat), lng: Number(r.lon) }));
}

/** 座標反查街道地址，例如「123 Main Street」；查不到時回傳 null。 */
export async function reverseGeocode(lat: number, lng: number, signal?: AbortSignal): Promise<string | null> {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lng), format: "jsonv2", zoom: "18" });
  const res = await fetch(`${BASE}/reverse?${params}`, {
    signal,
    headers: { Accept: "application/json", "Accept-Language": "en" },
  });
  if (!res.ok) return null;
  const r = (await res.json()) as NominatimResult;
  const a = r.address ?? {};
  const street = [a.house_number, a.road].filter(Boolean).join(" ");
  return street || r.display_name || null;
}

/** 兩點距離（公尺）。 */
export function distanceMeters(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const R = 6371000;
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLng = (b.lng - a.lng) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
