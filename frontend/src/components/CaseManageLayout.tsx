import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import { getDashboard } from "../api/endpoints";
import { CASE_COUNTS_EVENT } from "../lib/hooks";
import type { Dashboard } from "../api/types";

type AdminStats = NonNullable<Dashboard["admin"]>;

interface CaseNavItem {
  to: string;
  label: string;
  desc: string;
  /** 待處理件數；overdue 為需要特別注意的數字（例如逾期分派） */
  count: (s: AdminStats) => number;
  overdue?: (s: AdminStats) => number;
}

/** 案件管理的五個分類；順序依處理流程排列（回報 → 結果檢查，認養 → 日誌，許願）。 */
const CASE_NAV: CaseNavItem[] = [
  {
    to: "/manage/tickets",
    label: "問題案件",
    desc: "受理、分派、結案",
    count: (s) => s.pending_tickets + s.unassigned_tickets,
    overdue: (s) => s.overdue_assignments,
  },
  { to: "/manage/results", label: "維護結果", desc: "檢查處理結果", count: (s) => s.pending_results },
  { to: "/manage/adoptions", label: "認養申請", desc: "核准或駁回", count: (s) => s.pending_applications },
  { to: "/manage/care-logs", label: "維護日誌", desc: "審核、給分、違規", count: (s) => s.pending_logs },
  { to: "/manage/wishes", label: "種樹許願", desc: "審核、指派種植", count: (s) => s.pending_wishes },
];

/** 重新整理待處理件數的間隔（毫秒）；換頁、視窗回到前景與審核頁的件數變動時也會立即更新。 */
const REFRESH_MS = 30_000;

/**
 * 案件管理的共用版面：左側分類側欄（含各類待處理件數），右側為原本的審核頁。
 * 各審核頁的網址不變，舊連結與首頁的待辦數字都能直接連到對應分類。
 */
export default function CaseManageLayout() {
  const location = useLocation();
  const [stats, setStats] = useState<AdminStats | null>(null);
  const navRef = useRef<HTMLElement>(null);

  // 窄螢幕的分類列可橫向捲動，換頁後把目前分類捲到可見範圍
  useEffect(() => {
    navRef.current?.querySelector(".active")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [location.pathname]);

  const refresh = useCallback(() => {
    getDashboard()
      .then((d) => setStats(d.admin ?? null))
      .catch(() => undefined);
  }, []);

  useEffect(refresh, [refresh, location.pathname]);
  useEffect(() => {
    const timer = window.setInterval(refresh, REFRESH_MS);
    window.addEventListener("focus", refresh);
    // 審核頁的件數有變（審核、取消、分派等）時立即更新
    window.addEventListener(CASE_COUNTS_EVENT, refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      window.removeEventListener(CASE_COUNTS_EVENT, refresh);
    };
  }, [refresh]);

  const total = stats ? CASE_NAV.reduce((sum, item) => sum + item.count(stats), 0) : null;

  return (
    <div className="case-layout">
      <aside className="case-sidebar" aria-label="案件分類">
        <div className="case-sidebar-title">
          案件管理
          {total !== null && <span className="muted small">待處理 {total} 件</span>}
        </div>
        <nav ref={navRef}>
          {CASE_NAV.map((item) => {
            const count = stats ? item.count(stats) : null;
            const overdue = stats && item.overdue ? item.overdue(stats) : 0;
            return (
              <NavLink key={item.to} to={item.to} className="case-nav-item">
                <span className="case-nav-text">
                  <b>{item.label}</b>
                  <span>{item.desc}</span>
                </span>
                <span className="case-nav-badges">
                  {overdue > 0 && (
                    <span className="case-badge error" title={`${overdue} 筆分派已逾期`}>
                      逾期 {overdue}
                    </span>
                  )}
                  {count !== null && count > 0 && (
                    <span className="case-badge" title="待處理件數">
                      {count}
                    </span>
                  )}
                </span>
              </NavLink>
            );
          })}
        </nav>
      </aside>
      <div className="case-content">
        <Outlet />
      </div>
    </div>
  );
}
