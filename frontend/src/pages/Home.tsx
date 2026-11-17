import { useEffect, useState } from "react";

import { ApiError, getHealth, type HealthResponse } from "../api/client";

type State =
  | { kind: "loading" }
  | { kind: "ok"; data: HealthResponse }
  | { kind: "error"; message: string };

export default function Home() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((data) => !cancelled && setState({ kind: "ok", data }))
      .catch((err: unknown) => {
        if (cancelled) return;
        const message =
          err instanceof ApiError ? `HTTP ${err.status}` : err instanceof Error ? err.message : "未知錯誤";
        setState({ kind: "error", message });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section>
      <h1>路樹維護系統</h1>
      <p className="summary muted">
        管理行政區路段上的路樹清冊、巡查紀錄與維護工單（修剪、病蟲害防治、扶正、移除、補植）。
      </p>
      <h2>系統狀態</h2>
      <div className="card">
        <div className="row">
          <span>後端 API</span>
          <Status ok={state.kind === "ok"} loading={state.kind === "loading"} />
        </div>
        <div className="row">
          <span>資料庫</span>
          <Status ok={state.kind === "ok" && state.data.database} loading={state.kind === "loading"} />
        </div>
        {state.kind === "error" && <p className="error">無法連線後端：{state.message}</p>}
      </div>
    </section>
  );
}

function Status({ ok, loading }: { ok: boolean; loading: boolean }) {
  if (loading) return <span className="badge">檢查中…</span>;
  return <span className={`badge ${ok ? "badge-ok" : "badge-error"}`}>{ok ? "正常" : "異常"}</span>;
}
