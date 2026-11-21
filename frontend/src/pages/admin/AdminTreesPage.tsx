import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { createTree, listSpecies, listTrees, listZipcodes, removeTree, restoreTree, updateTree } from "../../api/endpoints";
import {
  TREE_HEALTH_LABEL,
  TREE_HEALTH_TONE,
  TREE_STATUS_LABEL,
  TREE_STATUS_TONE,
  type Tree,
  type TreeHealth,
  type TreeInput,
  type TreeStatus,
} from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  InfoNote,
  Modal,
  Pager,
  PageHeader,
  Pill,
  Segmented,
  TableWrap,
  Toolbar,
  TreeFlags,
} from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { useAction, useAsync, useDebounced } from "../../lib/hooks";

const PAGE_SIZE = 15;

type Scope = "true" | "false" | "all";

/** 管理路樹資料（企畫書 1.1.4-8）：新增、編輯，移除採軟刪除保留歷史資料。 */
export default function AdminTreesPage() {
  const [scope, setScope] = useState<Scope>("true");
  const [search, setSearch] = useState("");
  const [zipcode, setZipcode] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Tree | null>(null);
  const [creating, setCreating] = useState(false);
  const debouncedSearch = useDebounced(search);
  const action = useAction();

  const zipcodes = useAsync(() => listZipcodes(), []);
  const trees = useAsync(
    () =>
      listTrees({
        is_active: scope === "all" ? "all" : scope === "true",
        search: debouncedSearch,
        zipcode,
        page,
        page_size: PAGE_SIZE,
      }),
    [scope, debouncedSearch, zipcode, page],
  );

  return (
    <>
      <PageHeader
        title="路樹管理"
        description="新增路樹、編輯既有資料，或將已移除的樹木標示為停用。移除採軟刪除，原有案件、認養與維護紀錄都會保留。"
        actions={
          <button className="btn primary" onClick={() => setCreating(true)}>
            新增路樹
          </button>
        }
      />

      <Toolbar>
        <Segmented<Scope>
          value={scope}
          onChange={(value) => {
            setScope(value);
            setPage(1);
          }}
          options={[
            { value: "true", label: "使用中" },
            { value: "false", label: "已停用" },
            { value: "all", label: "全部" },
          ]}
        />
        <Field label="關鍵字">
          <input
            type="search"
            value={search}
            placeholder="編號、地址或樹種"
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            style={{ minWidth: 200 }}
          />
        </Field>
        <Field label="郵遞區號">
          <select
            value={zipcode}
            onChange={(e) => {
              setZipcode(e.target.value);
              setPage(1);
            }}
          >
            <option value="">全部</option>
            {(zipcodes.data ?? []).map((z) => (
              <option key={z.zipcode} value={z.zipcode}>
                {z.zipcode}（{z.borough}）
              </option>
            ))}
          </select>
        </Field>
      </Toolbar>

      {action.error && <ErrorNote message={action.error} />}

      <AsyncBlock state={trees} empty={<EmptyState title="沒有符合條件的路樹" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的路樹" />
          ) : (
            <>
              <TableWrap>
                <table className="table">
                  <thead>
                    <tr>
                      <th>編號</th>
                      <th>地址</th>
                      <th>樹種</th>
                      <th>狀態</th>
                      <th>健康</th>
                      <th>問題</th>
                      <th>認養</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((tree) => (
                      <tr key={tree.tree_id}>
                        <td className="num">
                          <Link to={`/trees/${tree.tree_id}`}>#{tree.tree_id}</Link>
                          {!tree.is_active && (
                            <span className="sub">
                              <Pill tone="error">已停用</Pill>
                            </span>
                          )}
                        </td>
                        <td className="wrap">
                          {tree.address}
                          <span className="sub">
                            {tree.zipcode} {tree.borough}
                          </span>
                        </td>
                        <td className="small">{tree.spc_common ?? <span className="muted">未登錄</span>}</td>
                        <td>
                          <Pill tone={TREE_STATUS_TONE[tree.status]}>{TREE_STATUS_LABEL[tree.status]}</Pill>
                        </td>
                        <td>
                          {tree.health ? (
                            <Pill tone={TREE_HEALTH_TONE[tree.health]}>{TREE_HEALTH_LABEL[tree.health]}</Pill>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          <TreeFlags tree={tree} />
                        </td>
                        <td className="small">
                          {tree.is_adopted ? (
                            <Pill tone="ok">{tree.adopter_name}</Pill>
                          ) : tree.adoption_open ? (
                            <span className="muted">開放</span>
                          ) : (
                            <span className="muted">未開放</span>
                          )}
                        </td>
                        <td className="actions">
                          <div>
                            <button className="btn small" onClick={() => setEditing(tree)}>
                              編輯
                            </button>
                            {tree.is_active ? (
                              <button
                                className="btn small danger"
                                disabled={action.busy}
                                onClick={() => {
                                  const extra = tree.is_adopted ? `\n\n這棵樹目前由 ${tree.adopter_name} 認養，停用後認養關係會一併結束。` : "";
                                  if (!window.confirm(`確定要將路樹 #${tree.tree_id} 標示為停用嗎？${extra}`)) return;
                                  void action.run(() => removeTree(tree.tree_id)).then((ok) => ok && trees.reload());
                                }}
                              >
                                停用
                              </button>
                            ) : (
                              <button
                                className="btn small"
                                disabled={action.busy}
                                onClick={() => action.run(() => restoreTree(tree.tree_id)).then((ok) => ok && trees.reload())}
                              >
                                恢復
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <Pager page={page} count={data.count} pageSize={PAGE_SIZE} onChange={setPage} />
            </>
          )
        }
      </AsyncBlock>

      {(editing || creating) && (
        <TreeModal
          tree={editing}
          onClose={() => {
            setEditing(null);
            setCreating(false);
          }}
          onDone={() => {
            setEditing(null);
            setCreating(false);
            trees.reload();
          }}
        />
      )}
    </>
  );
}

const EMPTY_FORM: TreeInput = {
  tree_id: 0,
  spc_common: null,
  zipcode: "",
  address: "",
  latitude: 0,
  longitude: 0,
  status: "Alive",
  health: "Good",
  root_stone: false,
  trunk_wire: false,
  brch_light: false,
  brch_shoe: false,
  adoption_open: true,
};

function TreeModal({ tree, onClose, onDone }: { tree: Tree | null; onClose: () => void; onDone: () => void }) {
  const zipcodes = useAsync(() => listZipcodes(), []);
  const species = useAsync(() => listSpecies(), []);
  const [form, setForm] = useState<TreeInput>(tree ? { ...tree } : EMPTY_FORM);
  const action = useAction();
  const isNew = tree === null;

  function set<K extends keyof TreeInput>(key: K, value: TreeInput[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => (isNew ? createTree(form) : updateTree(tree.tree_id, form)));
    if (ok) onDone();
  }

  return (
    <Modal title={isNew ? "新增路樹" : `編輯路樹 #${tree.tree_id}`} onClose={onClose} width={640}>
      <form className="form" onSubmit={onSubmit}>
        {isNew && (
          <>
            <InfoNote>路樹編號沿用原始資料集的 tree_id，不會自動遞增，請輸入現場掛牌編號。</InfoNote>
            <Field label="路樹編號" required>
              <input
                type="number"
                value={form.tree_id || ""}
                onChange={(e) => set("tree_id", Number(e.target.value))}
                required
              />
            </Field>
          </>
        )}

        <div className="field-row">
          <Field label="郵遞區號" required>
            <select value={form.zipcode} onChange={(e) => set("zipcode", e.target.value)} required>
              <option value="">請選擇</option>
              {(zipcodes.data ?? []).map((z) => (
                <option key={z.zipcode} value={z.zipcode}>
                  {z.zipcode}（{z.borough}）
                </option>
              ))}
            </select>
          </Field>

          <Field label="樹種">
            <select value={form.spc_common ?? ""} onChange={(e) => set("spc_common", e.target.value || null)}>
              <option value="">未登錄</option>
              {(species.data ?? []).map((s) => (
                <option key={s.spc_common} value={s.spc_common}>
                  {s.spc_common}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Field label="地址" required>
          <input
            type="text"
            value={form.address}
            maxLength={150}
            onChange={(e) => set("address", e.target.value)}
            required
          />
        </Field>

        <div className="field-row">
          <Field label="緯度" required>
            <input
              type="number"
              step="0.000001"
              value={form.latitude}
              onChange={(e) => set("latitude", Number(e.target.value))}
              required
            />
          </Field>
          <Field label="經度" required>
            <input
              type="number"
              step="0.000001"
              value={form.longitude}
              onChange={(e) => set("longitude", Number(e.target.value))}
              required
            />
          </Field>
        </div>

        <div className="field-row">
          <Field label="樹木狀態" required>
            <select value={form.status} onChange={(e) => set("status", e.target.value as TreeStatus)}>
              {Object.entries(TREE_STATUS_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="健康程度">
            <select value={form.health ?? ""} onChange={(e) => set("health", (e.target.value || null) as TreeHealth | null)}>
              <option value="">未評估</option>
              {Object.entries(TREE_HEALTH_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Field label="現場狀況">
          <div className="check-grid">
            {(
              [
                ["root_stone", "根部受鋪面或石塊限制"],
                ["trunk_wire", "樹幹受電線或繩索纏繞"],
                ["brch_light", "枝條碰觸路燈"],
                ["brch_shoe", "枝條纏有鞋子等異物"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className={`check-card${form[key] ? " on" : ""}`}>
                <input type="checkbox" checked={form[key]} onChange={(e) => set(key, e.target.checked)} />
                <span className="small">{label}</span>
              </label>
            ))}
          </div>
        </Field>

        <label className="check">
          <input type="checkbox" checked={form.adoption_open} onChange={(e) => set("adoption_open", e.target.checked)} />
          開放認養
        </label>

        {!isNew && !tree.is_active && (
          <div className="note note-warn">
            這棵路樹目前為停用狀態（{formatDateTime(tree.removed_at)}），編輯後仍維持停用，需另外按「恢復」。
          </div>
        )}

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "儲存中…" : isNew ? "新增路樹" : "儲存變更"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
