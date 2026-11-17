import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { getOptions, listDistricts, listSpecies, listTrees, type TreeFilters } from "../../api/trees";
import { HealthBadge } from "../../components/Badges";
import Pager from "../../components/Pager";
import { useAsync } from "../../hooks";

const FILTER_KEYS = ["q", "district", "species", "health", "status"] as const;

export default function TreesPage() {
  const [params, setParams] = useSearchParams();
  const filters: TreeFilters = Object.fromEntries(
    [...FILTER_KEYS, "page"].map((k) => [k, params.get(k) ?? ""]).filter(([, v]) => v),
  );
  const page = Number(filters.page ?? 1);
  const key = params.toString();

  const [trees] = useAsync(() => listTrees(filters), [key]);
  const [refs] = useAsync(() => Promise.all([getOptions(), listDistricts(), listSpecies()]), []);
  const [q, setQ] = useState(filters.q ?? "");

  function setFilter(name: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "page") next.delete("page");
    setParams(next);
  }

  function onSearch(e: FormEvent) {
    e.preventDefault();
    setFilter("q", q.trim());
  }

  const [options, districts, species] = refs.kind === "ok" ? refs.data : [null, [], []];

  return (
    <section>
      <h1>路樹清冊</h1>

      <form className="toolbar" onSubmit={onSearch}>
        <label>
          關鍵字
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="樹籍編號 / 路段 / 樹種" />
        </label>
        <label>
          行政區
          <select value={filters.district ?? ""} onChange={(e) => setFilter("district", e.target.value)}>
            <option value="">全部</option>
            {districts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          樹種
          <select value={filters.species ?? ""} onChange={(e) => setFilter("species", e.target.value)}>
            <option value="">全部</option>
            {species.map((s) => (
              <option key={s.id} value={s.id}>
                {s.common_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          健康狀態
          <select value={filters.health ?? ""} onChange={(e) => setFilter("health", e.target.value)}>
            <option value="">全部</option>
            {options?.tree_health.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          狀態
          <select value={filters.status ?? ""} onChange={(e) => setFilter("status", e.target.value)}>
            <option value="">全部</option>
            {options?.tree_status.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <button className="btn primary">搜尋</button>
      </form>

      {trees.kind === "loading" && <p className="muted">載入中…</p>}
      {trees.kind === "error" && <p className="error">{trees.message}</p>}
      {trees.kind === "ok" &&
        (trees.data.results.length === 0 ? (
          <div className="card empty">沒有符合條件的路樹</div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>樹籍編號</th>
                    <th>樹種</th>
                    <th>行政區 / 路段</th>
                    <th className="num">樹高 (m)</th>
                    <th className="num">胸徑 (cm)</th>
                    <th>健康狀態</th>
                    <th>最近巡查</th>
                    <th className="num">未結工單</th>
                  </tr>
                </thead>
                <tbody>
                  {trees.data.results.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <Link to={`/trees/list/${t.id}`}>{t.code}</Link>
                        {t.status === "removed" && <span className="tag">{t.status_display}</span>}
                      </td>
                      <td>{t.species_name}</td>
                      <td>
                        {t.district_name} {t.road_name}
                      </td>
                      <td className="num">{t.height_m ?? "—"}</td>
                      <td className="num">{t.dbh_cm ?? "—"}</td>
                      <td>
                        <HealthBadge value={t.health} label={t.health_display} />
                      </td>
                      <td className="nowrap">{t.last_inspected_on ?? "—"}</td>
                      <td className="num">{t.open_task_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} count={trees.data.count} onChange={(p) => setFilter("page", String(p))} />
          </>
        ))}
    </section>
  );
}
