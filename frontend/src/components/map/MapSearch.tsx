import { useEffect, useRef, useState, type FormEvent } from "react";

import { errorMessage } from "../../api/client";
import { searchPlaces, type Place } from "../../api/geocode";
import { listTrees, type TreeQuery } from "../../api/endpoints";
import type { Tree } from "../../api/types";

interface Props {
  /** 搜尋路樹時一併套用的條件（例如只找可認養的樹） */
  filters?: TreeQuery;
  onPickTree?: (tree: Tree) => void;
  onPickPlace: (place: Place) => void;
  /** 是否搜尋路樹資料（許願頁只需要地點） */
  searchTrees?: boolean;
  placeholder?: string;
}

/**
 * 地圖檢索：以路樹編號 / 地址 / 樹種搜尋資料庫中的路樹，
 * 同時以 OpenStreetMap 搜尋地點（街道、地標），點選結果後移動地圖。
 */
export default function MapSearch({
  filters,
  onPickTree,
  onPickPlace,
  searchTrees = true,
  placeholder = "路樹編號、地址、樹種或地點",
}: Props) {
  const [q, setQ] = useState("");
  const [trees, setTrees] = useState<Tree[] | null>(null);
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ctrl = useRef<AbortController | null>(null);

  useEffect(() => () => ctrl.current?.abort(), []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const query = q.trim();
    if (!query) return;
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    setBusy(true);
    setError(null);
    const [t, p] = await Promise.allSettled([
      searchTrees ? listTrees({ ...filters, search: query.replace(/^#/, ""), page_size: 20 }) : Promise.resolve(null),
      // 純數字視為路樹編號，不必查地點
      /^#?\d+$/.test(query) && searchTrees ? Promise.resolve([]) : searchPlaces(query, c.signal),
    ]);
    if (c.signal.aborted) return;
    setTrees(t.status === "fulfilled" && t.value ? t.value.results : searchTrees ? [] : null);
    setPlaces(p.status === "fulfilled" ? p.value : []);
    if (t.status === "rejected") setError(`路樹搜尋失敗：${errorMessage(t.reason)}`);
    else if (p.status === "rejected") setError("地點搜尋暫時無法使用（OpenStreetMap 無回應）");
    setBusy(false);
  }

  function clear() {
    setTrees(null);
    setPlaces(null);
    setError(null);
  }

  const hasResults = trees !== null || places !== null;
  const empty = hasResults && !trees?.length && !places?.length;

  return (
    <div className="map-search">
      <form onSubmit={onSubmit} className="map-search-form">
        <input
          type="search"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            if (!e.target.value) clear();
          }}
          placeholder={placeholder}
          aria-label="地圖檢索"
        />
        <button className="btn small" type="submit" disabled={busy || !q.trim()}>
          {busy ? "搜尋中…" : "搜尋"}
        </button>
      </form>
      {error && <p className="error small">{error}</p>}
      {hasResults && (
        <div className="map-search-results">
          {empty && <p className="muted small">找不到符合的結果</p>}
          {trees && trees.length > 0 && (
            <>
              <div className="map-search-group">路樹</div>
              <ul>
                {trees.map((t) => (
                  <li key={t.tree_id}>
                    <button
                      type="button"
                      onClick={() => {
                        onPickTree?.(t);
                        clear();
                      }}
                    >
                      <strong>#{t.tree_id}</strong> {t.spc_common ?? "未登錄樹種"}
                      <span className="muted small"> · {t.address}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {places && places.length > 0 && (
            <>
              <div className="map-search-group">地點</div>
              <ul>
                {places.map((p) => (
                  <li key={`${p.lat},${p.lng}`}>
                    <button
                      type="button"
                      onClick={() => {
                        onPickPlace(p);
                        clear();
                      }}
                    >
                      {p.label}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          <button type="button" className="btn small" onClick={clear}>
            關閉結果
          </button>
        </div>
      )}
    </div>
  );
}
