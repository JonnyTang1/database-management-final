import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "../../api/client";
import { listTreesInBounds, type TreeQuery } from "../../api/endpoints";
import type { MapTree } from "../../api/types";
import type { MapView } from "./TreeMap";

/** 低於這個縮放等級不載入路樹，避免一次抓取整個城市的資料。 */
export const MIN_LOAD_ZOOM = 15;
const LIMIT = 2000;

interface State {
  trees: MapTree[];
  loading: boolean;
  truncated: boolean;
  tooFar: boolean;
  error: string | null;
}

/**
 * 依地圖可視範圍（bbox）與篩選條件載入路樹；移動地圖時自動重新查詢。
 * 回傳的 onViewChange 交給 <TreeMap onViewChange>。
 */
export function useTreesInView(filters: Omit<TreeQuery, "page" | "page_size">) {
  const [view, setView] = useState<MapView | null>(null);
  const [state, setState] = useState<State>({ trees: [], loading: false, truncated: false, tooFar: false, error: null });
  const [reloadKey, setReloadKey] = useState(0);
  const filterKey = JSON.stringify(filters);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (!view) return;
    if (view.zoom < MIN_LOAD_ZOOM) {
      setState({ trees: [], loading: false, truncated: false, tooFar: true, error: null });
      return;
    }
    let cancelled = false;
    setState((s) => ({ ...s, loading: true, tooFar: false }));
    // 短暫延遲，連續拖曳地圖時只送出最後一次查詢
    timer.current = window.setTimeout(() => {
      listTreesInBounds({ ...(JSON.parse(filterKey) as TreeQuery), bbox: view.bbox, limit: LIMIT })
        .then((res) => {
          if (cancelled) return;
          setState({ trees: res.results, loading: false, truncated: res.truncated, tooFar: false, error: null });
        })
        .catch((err: unknown) => {
          if (cancelled) return;
          setState((s) => ({ ...s, loading: false, error: errorMessage(err) }));
        });
    }, 250);
    return () => {
      window.clearTimeout(timer.current);
      cancelled = true;
    };
  }, [view?.bbox, view?.zoom, filterKey, reloadKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const reload = useCallback(() => setReloadKey((k) => k + 1), []);
  return { ...state, view, onViewChange: setView, reload };
}

/** 地圖上方的載入狀態提示。 */
export function mapStatusText(s: { loading: boolean; truncated: boolean; tooFar: boolean; error: string | null; trees: unknown[] }) {
  if (s.error) return `載入路樹失敗：${s.error}`;
  if (s.tooFar) return "請放大地圖以顯示路樹";
  if (s.loading) return "載入中…";
  if (s.truncated) return `此範圍路樹過多，僅顯示 ${s.trees.length} 棵，請放大地圖`;
  return null;
}
