import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { USE_MOCK } from "../api/client";
import { ROLE_LABEL } from "../api/types";
import { useAuth, type Role } from "../auth";
import ErrorBoundary from "./ErrorBoundary";

interface NavItem {
  label: string;
  to: string;
  end?: boolean;
  /** 非 SPA 頁面（Django 資料後台），需整頁跳轉 */
  external?: boolean;
}

/** 直接顯示在導覽列上的項目；roles 省略代表所有人（含未登入）都看得到。 */
const MAIN_ITEMS: (NavItem & { roles?: Role[] })[] = [
  { label: "首頁", to: "/", end: true },
  { label: "路樹查詢", to: "/trees" },
  { label: "我要回報", to: "/report" },
  { label: "我的案件", to: "/my/tickets", roles: ["general", "worker", "admin"] },
  { label: "我的認養", to: "/my/adoptions", roles: ["general", "worker", "admin"] },
  { label: "待辦工作", to: "/my/tasks", roles: ["general", "worker", "admin"] },
  { label: "種樹許願", to: "/wishes", roles: ["general", "worker", "admin"] },
];

/**
 * 角色專用的項目收在下拉選單裡。
 * 管理員有 8 項功能，全部平鋪會讓導覽列在一般筆電寬度下溢出。
 */
const MENUS: { label: string; roles: Role[]; prefix: string; items: NavItem[] }[] = [
  {
    label: "維護作業",
    roles: ["worker"],
    prefix: "/worker",
    items: [
      { label: "維護範圍", to: "/worker/area" },
      { label: "種植工作", to: "/worker/planting" },
    ],
  },
  {
    label: "管理",
    roles: ["admin"],
    prefix: "/manage",
    items: [
      { label: "案件審核與分派", to: "/manage/tickets" },
      { label: "維護結果檢查", to: "/manage/results" },
      { label: "認養申請審核", to: "/manage/adoptions" },
      { label: "維護日誌與積分", to: "/manage/care-logs" },
      { label: "停權管理", to: "/manage/suspensions" },
      { label: "種樹許願審核", to: "/manage/wishes" },
      { label: "維護人員範圍", to: "/manage/workers" },
      { label: "使用者管理", to: "/manage/users" },
      { label: "路樹管理", to: "/manage/trees" },
      { label: "資料後台（Django）", to: "/admin/", external: true },
    ],
  },
];

export default function Layout() {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  // 載入登入狀態期間只顯示公開項目，避免選單閃爍
  const current = loading ? null : user;
  const items = MAIN_ITEMS.filter((item) => !item.roles || (current && item.roles.includes(current.role)));
  const menus = MENUS.filter((menu) => current && menu.roles.includes(current.role));

  return (
    <div className="app">
      {USE_MOCK && (
        <div className="mock-banner">
          <span>示範資料模式：目前由前端內建的 mock API 提供資料，重新整理後異動會還原</span>
        </div>
      )}

      <header className="app-header">
        <Link className="brand" to="/">
          <span className="brand-mark" aria-hidden="true">
            🌳
          </span>
          路樹維護系統
        </Link>

        <nav aria-label="主選單">
          {items.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end}>
              {item.label}
            </NavLink>
          ))}
          {menus.map((menu) => (
            <NavMenu
              key={menu.label}
              label={menu.label}
              items={menu.items}
              active={location.pathname.startsWith(menu.prefix)}
            />
          ))}
        </nav>

        {!loading &&
          (user ? (
            <div className="user">
              <Link className="user-link" to="/profile" title="個人資料">
                <span className="avatar" aria-hidden="true">
                  {user.name.slice(0, 1)}
                </span>
                <span className="user-name">
                  <b>{user.name}</b>
                  <span>{ROLE_LABEL[user.role]}</span>
                </span>
              </Link>
              <button className="btn small ghost" onClick={() => logout()}>
                登出
              </button>
            </div>
          ) : (
            <div className="user">
              <Link className="btn small ghost" to="/register">
                註冊
              </Link>
              <Link className="btn small primary" to="/login">
                登入
              </Link>
            </div>
          ))}
      </header>

      <main className="app-main">
        {/* 以路徑為 key：頁面出錯後切換到其他頁面即可恢復 */}
        <ErrorBoundary key={location.pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>
    </div>
  );
}

function NavMenu({ label, items, active }: { label: string; items: NavItem[]; active: boolean }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const location = useLocation();

  // 換頁後自動關閉
  useEffect(() => setOpen(false), [location.pathname]);

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClickOutside);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  return (
    <div className="nav-menu" ref={ref}>
      <button
        type="button"
        className={`nav-menu-btn${active ? " active" : ""}`}
        aria-expanded={open}
        aria-haspopup="true"
        onClick={() => setOpen((v) => !v)}
      >
        {label}
        <span aria-hidden="true" className="caret">
          ▾
        </span>
      </button>
      {open && (
        <div className="nav-menu-list" role="menu">
          {items.map((item) =>
            item.external ? (
              <a key={item.to} href={item.to} role="menuitem">
                {item.label}
              </a>
            ) : (
              <NavLink key={item.to} to={item.to} role="menuitem">
                {item.label}
              </NavLink>
            ),
          )}
        </div>
      )}
    </div>
  );
}
