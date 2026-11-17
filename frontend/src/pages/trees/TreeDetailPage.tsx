import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { errorMessage } from "../../api/client";
import {
  createInspection,
  getOptions,
  getTree,
  listInspections,
  listTasks,
  type Health,
  type InspectionInput,
} from "../../api/trees";
import { HealthBadge, TaskStatusBadge } from "../../components/Badges";
import { useAsync } from "../../hooks";

const today = () => new Date().toLocaleDateString("sv-SE"); // YYYY-MM-DD（本地時區）

export default function TreeDetailPage() {
  const { id = "" } = useParams();
  const [tree, reloadTree] = useAsync(() => getTree(id), [id]);
  const [inspections, reloadInspections] = useAsync(() => listInspections({ tree: id }), [id]);
  const [tasks] = useAsync(() => listTasks({ tree: id }), [id]);

  if (tree.kind === "loading") return <p className="muted">載入中…</p>;
  if (tree.kind === "error") return <p className="error">{tree.message}</p>;
  const t = tree.data;

  return (
    <section>
      <p className="small">
        <Link to="/trees/list">← 路樹清冊</Link>
      </p>
      <h1>
        {t.code} <HealthBadge value={t.health} label={t.health_display} />
        {t.status === "removed" && <span className="tag">{t.status_display}</span>}
      </h1>

      <div className="card wide">
        <dl className="stats">
          <Field label="樹種" value={t.species_name} />
          <Field label="位置" value={`${t.district_name} ${t.road_name}`} />
          <Field label="座標" value={t.latitude && t.longitude ? `${t.latitude}, ${t.longitude}` : null} />
          <Field label="樹高" value={t.height_m && `${t.height_m} m`} />
          <Field label="胸高直徑" value={t.dbh_cm && `${t.dbh_cm} cm`} />
          <Field label="種植日期" value={t.planted_on} />
        </dl>
        {t.notes && <p className="muted">{t.notes}</p>}
      </div>

      <div className="section">
        <h2>新增巡查</h2>
        <InspectionForm
          treeId={t.id}
          onCreated={() => {
            reloadTree();
            reloadInspections();
          }}
        />
      </div>

      <div className="section">
        <h2>巡查紀錄</h2>
        {inspections.kind === "ok" && inspections.data.results.length === 0 && <p className="muted">尚無巡查紀錄</p>}
        {inspections.kind === "ok" && inspections.data.results.length > 0 && (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>日期</th>
                  <th>健康狀態</th>
                  <th>異常</th>
                  <th>巡查人員</th>
                  <th>描述</th>
                </tr>
              </thead>
              <tbody>
                {inspections.data.results.map((i) => (
                  <tr key={i.id}>
                    <td className="nowrap">{i.inspected_on}</td>
                    <td>
                      <HealthBadge value={i.health} label={i.health_display} />
                    </td>
                    <td>
                      {[i.has_pests && "病蟲害", i.is_leaning && "傾斜", i.has_broken_branches && "斷枝"]
                        .filter(Boolean)
                        .join("、") || "—"}
                    </td>
                    <td>{i.inspector_name ?? "—"}</td>
                    <td>{i.notes || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="section">
        <h2>維護工單</h2>
        {tasks.kind === "ok" && tasks.data.results.length === 0 && <p className="muted">尚無維護工單</p>}
        {tasks.kind === "ok" && tasks.data.results.length > 0 && (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>類型</th>
                  <th>優先</th>
                  <th>狀態</th>
                  <th>預定日期</th>
                  <th>完成日期</th>
                </tr>
              </thead>
              <tbody>
                {tasks.data.results.map((k) => (
                  <tr key={k.id}>
                    <td>{k.id}</td>
                    <td>{k.kind_display}</td>
                    <td>{k.priority_display}</td>
                    <td>
                      <TaskStatusBadge value={k.status} label={k.status_display} />
                    </td>
                    <td>{k.scheduled_on ?? "—"}</td>
                    <td>{k.completed_on ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

function Field({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value || "—"}</dd>
    </div>
  );
}

function InspectionForm({ treeId, onCreated }: { treeId: number; onCreated: () => void }) {
  const [options] = useAsync(getOptions, []);
  const empty = (): InspectionInput => ({
    tree: treeId,
    inspected_on: today(),
    health: "normal",
    has_pests: false,
    is_leaning: false,
    has_broken_branches: false,
    notes: "",
  });
  const [form, setForm] = useState<InspectionInput>(empty);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = <K extends keyof InspectionInput>(k: K, v: InspectionInput[K]) => setForm((f) => ({ ...f, [k]: v }));

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await createInspection(form);
      setForm(empty());
      onCreated();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card wide form" onSubmit={onSubmit}>
      <div className="toolbar tight">
        <label>
          巡查日期
          <input
            type="date"
            value={form.inspected_on}
            max={today()}
            onChange={(e) => set("inspected_on", e.target.value)}
            required
          />
        </label>
        <label>
          健康狀態
          <select value={form.health} onChange={(e) => set("health", e.target.value as Health)}>
            {options.kind === "ok" &&
              options.data.tree_health.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
          </select>
        </label>
        <label className="checkbox">
          <input type="checkbox" checked={form.has_pests} onChange={(e) => set("has_pests", e.target.checked)} />
          病蟲害
        </label>
        <label className="checkbox">
          <input type="checkbox" checked={form.is_leaning} onChange={(e) => set("is_leaning", e.target.checked)} />
          傾斜
        </label>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={form.has_broken_branches}
            onChange={(e) => set("has_broken_branches", e.target.checked)}
          />
          斷枝
        </label>
      </div>
      <label>
        描述
        <textarea rows={2} value={form.notes} onChange={(e) => set("notes", e.target.value)} />
      </label>
      {error && <p className="error">{error}</p>}
      <div>
        <button className="btn primary" disabled={busy}>
          {busy ? "儲存中…" : "新增巡查"}
        </button>
      </div>
    </form>
  );
}
