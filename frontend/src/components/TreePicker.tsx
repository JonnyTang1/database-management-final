import { useEffect, useRef, useState } from "react";

import { listTrees, type TreeQuery } from "../api/endpoints";
import type { Tree } from "../api/types";
import { useDebounced } from "../lib/hooks";

/**
 * 以編號或地址搜尋路樹的下拉選擇器。
 *
 * 資料庫中的路樹數量很大，不適合一次載入做成 <select>，因此改成輸入關鍵字
 * 後向後端查詢（`GET /api/trees/?search=`），只取前幾筆顯示。
 */
export default function TreePicker({
  value,
  onChange,
  filter,
  placeholder = "輸入路樹編號或地址搜尋…",
}: {
  value: Tree | null;
  onChange: (tree: Tree | null) => void;
  /** 額外的查詢條件，例如只列出可申請認養的樹 */
  filter?: TreeQuery;
  placeholder?: string;
}) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [options, setOptions] = useState<Tree[]>([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);
  const search = useDebounced(text, 300);
  const filterKey = JSON.stringify(filter ?? {});

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true);
    listTrees({ ...(JSON.parse(filterKey) as TreeQuery), search, page_size: 8 })
      .then((page) => !cancelled && setOptions(page.results))
      .catch(() => !cancelled && setOptions([]))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [search, open, filterKey]);

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  function pick(tree: Tree) {
    onChange(tree);
    setText("");
    setOpen(false);
  }

  if (value) {
    return (
      <div className="tree-picked">
        <div>
          <strong>#{value.tree_id}</strong> {value.address}
          <div className="muted small">
            {value.spc_common ?? "未登錄樹種"} · {value.zipcode} {value.borough}
          </div>
        </div>
        <button type="button" className="btn small" onClick={() => onChange(null)}>
          更換
        </button>
      </div>
    );
  }

  return (
    <div className="combobox" ref={boxRef}>
      <input
        type="text"
        value={text}
        placeholder={placeholder}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((i) => Math.min(i + 1, options.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((i) => Math.max(i - 1, 0));
          } else if (e.key === "Enter" && options[active]) {
            e.preventDefault();
            pick(options[active]);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
        role="combobox"
        aria-expanded={open}
        aria-controls="tree-picker-list"
        autoComplete="off"
      />
      {open && (
        <ul className="combobox-list" id="tree-picker-list" role="listbox">
          {loading && <li className="muted">搜尋中…</li>}
          {!loading && options.length === 0 && <li className="muted">找不到符合的路樹</li>}
          {!loading &&
            options.map((tree, i) => (
              <li
                key={tree.tree_id}
                role="option"
                aria-selected={i === active}
                className={i === active ? "active" : ""}
                onMouseEnter={() => setActive(i)}
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(tree);
                }}
              >
                <span>
                  <strong>#{tree.tree_id}</strong> {tree.address}
                </span>
                <span className="muted small nowrap">
                  {tree.spc_common ?? "未登錄"} · {tree.zipcode}
                </span>
              </li>
            ))}
        </ul>
      )}
    </div>
  );
}
