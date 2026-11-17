import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { hasAccess, useAuth, type Access } from "../auth";
import ErrorBoundary from "./ErrorBoundary";

interface NavItem {
  label: string;
  to: string;
  access: Access;
  end?: boolean;
  /** 非 SPA 頁面（例如 Django 管理後台），需整頁跳轉 */
  external?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { label: "首頁", to: "/", access: "public", end: true },
  { label: "總覽", to: "/trees", access: "user", end: true },
  { label: "路樹清冊", to: "/trees/list", access: "user" },
  { label: "維護工單", to: "/trees/tasks", access: "user" },
  { label: "管理後台", to: "/admin/", access: "staff", external: true },
];

export default function Layout() {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  // 載入登入狀態期間只顯示公開項目，避免選單閃爍
  const items = NAV_ITEMS.filter((item) => hasAccess(loading ? null : user, item.access));

  return (
    <div className="app">
      <header className="app-header">
        <Link className="brand" to="/">
          路樹維護系統
        </Link>
        <nav>
          {items.map((item) =>
            item.external ? (
              <a key={item.to} href={item.to}>
                {item.label}
              </a>
            ) : (
              <NavLink key={item.to} to={item.to} end={item.end}>
                {item.label}
              </NavLink>
            ),
          )}
        </nav>
        {!loading &&
          (user ? (
            <span className="user">
              {user.username}
              <button className="btn small" onClick={() => logout()}>
                登出
              </button>
            </span>
          ) : (
            <Link className="btn small" to="/login">
              登入
            </Link>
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
