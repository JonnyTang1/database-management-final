import { useState } from "react";
import { Link } from "react-router-dom";

import { listSpecies, listTrees, listZipcodes } from "../../api/endpoints";
import {
  TREE_HEALTH_LABEL,
  TREE_HEALTH_TONE,
  TREE_STATUS_LABEL,
  TREE_STATUS_TONE,
  type TreeHealth,
  type TreeStatus,
} from "../../api/types";
import { AsyncBlock, EmptyState, Field, Pager, PageHeader, Pill, TableWrap, Toolbar, TreeFlags } from "../../components/ui";
import { useAsync, useDebounced } from "../../lib/hooks";

const PAGE_SIZE = 15;

export default function TreeListPage() {
  const [search, setSearch] = useState("");
  const [zipcode, setZipcode] = useState("");
  const [spcCommon, setSpcCommon] = useState("");
  const [status, setStatus] = useState("");
  const [health, setHealth] = useState("");
  const [adoptable, setAdoptable] = useState(false);
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebounced(search);

  const zipcodes = useAsync(() => listZipcodes(), []);
  const species = useAsync(() => listSpecies(), []);
  const trees = useAsync(
    () =>
      listTrees({
        search: debouncedSearch,
        zipcode,
        spc_common: spcCommon,
        status,
        health,
        adoptable: adoptable || undefined,
        page,
        page_size: PAGE_SIZE,
      }),
    [debouncedSearch, zipcode, spcCommon, status, health, adoptable, page],
  );

  /** 改條件時回到第一頁，否則會停在不存在的頁數。 */
  function change<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setPage(1);
    };
  }

  return (
    <>
      <PageHeader
        title="路樹查詢"
        description="查詢每棵路樹的基本資料、健康狀態與認養情形。點選編號可查看案件紀錄並提出回報或認養申請。"
      />

      <Toolbar>
        <Field label="關鍵字">
          <input
            type="search"
            value={search}
            placeholder="路樹編號、地址或樹種"
            onChange={(e) => change(setSearch)(e.target.value)}
            style={{ minWidth: 220 }}
          />
        </Field>

        <Field label="郵遞區號">
          <select value={zipcode} onChange={(e) => change(setZipcode)(e.target.value)}>
            <option value="">全部</option>
            {(zipcodes.data ?? []).map((z) => (
              <option key={z.zipcode} value={z.zipcode}>
                {z.zipcode}（{z.borough}）
              </option>
            ))}
          </select>
        </Field>

        <Field label="樹種">
          <select value={spcCommon} onChange={(e) => change(setSpcCommon)(e.target.value)}>
            <option value="">全部</option>
            {(species.data ?? []).map((s) => (
              <option key={s.spc_common} value={s.spc_common}>
                {s.spc_common}
              </option>
            ))}
          </select>
        </Field>

        <Field label="狀態">
          <select value={status} onChange={(e) => change(setStatus)(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(TREE_STATUS_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>

        <Field label="健康">
          <select value={health} onChange={(e) => change(setHealth)(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(TREE_HEALTH_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>

        <label className="check">
          <input type="checkbox" checked={adoptable} onChange={(e) => change(setAdoptable)(e.target.checked)} />
          只看可申請認養
        </label>
      </Toolbar>

      <AsyncBlock state={trees} empty={<EmptyState title="沒有符合條件的路樹" hint="試著放寬篩選條件或改用其他關鍵字。" />}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="沒有符合條件的路樹" hint="試著放寬篩選條件或改用其他關鍵字。" />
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
                      <th className="num">待處理案件</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((tree) => (
                      <tr key={tree.tree_id}>
                        <td className="num">
                          <Link to={`/trees/${tree.tree_id}`}>#{tree.tree_id}</Link>
                        </td>
                        <td className="wrap">
                          {tree.address}
                          <span className="sub">
                            {tree.zipcode} {tree.borough}
                          </span>
                        </td>
                        <td>{tree.spc_common ?? <span className="muted">未登錄</span>}</td>
                        <td>
                          <Pill tone={TREE_STATUS_TONE[tree.status as TreeStatus]}>{TREE_STATUS_LABEL[tree.status]}</Pill>
                        </td>
                        <td>
                          {tree.health ? (
                            <Pill tone={TREE_HEALTH_TONE[tree.health as TreeHealth]}>{TREE_HEALTH_LABEL[tree.health]}</Pill>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          <TreeFlags tree={tree} />
                        </td>
                        <td>
                          {tree.is_adopted ? (
                            <Pill tone="ok">{tree.adopter_name}</Pill>
                          ) : tree.adoption_open && tree.status === "Alive" ? (
                            <Pill tone="info">開放認養</Pill>
                          ) : (
                            <span className="muted small">未開放</span>
                          )}
                        </td>
                        <td className="num">{tree.open_ticket_count || <span className="muted">0</span>}</td>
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
    </>
  );
}
