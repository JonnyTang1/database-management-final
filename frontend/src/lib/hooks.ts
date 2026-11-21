import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "../api/client";

export interface AsyncState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  /** 重新抓取資料（例如送出表單後） */
  reload: () => void;
  /** 就地更新資料，省去一次往返 */
  setData: (value: T) => void;
}

/**
 * 呼叫 API 並管理載入 / 錯誤狀態。
 *
 * `deps` 變動時會重新抓取；元件卸載後不會再 setState。
 */
export function useAsync<T>(fetcher: () => Promise<T>, deps: unknown[] = []): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  // fetcher 多半是行內箭頭函式，用 ref 保存避免把它放進 deps 造成無限迴圈
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetcherRef
      .current()
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { data, loading, error, reload, setData };
}

/**
 * 送出表單 / 執行動作的狀態管理：避免重複送出，並統一錯誤訊息。
 */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const run = useCallback(async (fn: () => Promise<unknown>, successMessage?: string) => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      await fn();
      if (successMessage) setDone(successMessage);
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    } finally {
      setBusy(false);
    }
  }, []);

  const reset = useCallback(() => {
    setError(null);
    setDone(null);
  }, []);

  return { busy, error, done, run, reset, setError };
}

/** 輸入框防抖，避免每打一個字就打一次 API。 */
export function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
