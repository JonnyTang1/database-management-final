import { Navigate, Route, Routes, useSearchParams } from "react-router-dom";

import { RequireAuth } from "./auth";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import LoginPage from "./pages/LoginPage";
import NotFound from "./pages/NotFound";
import RegisterPage from "./pages/RegisterPage";
import ProfilePage from "./pages/account/ProfilePage";
import AdminUserCreatePage from "./pages/admin/AdminUserCreatePage";
import AdminUsersPage from "./pages/admin/AdminUsersPage";
import MyAdoptionsPage from "./pages/adoptions/MyAdoptionsPage";
import AdminAdoptionsPage from "./pages/admin/AdminAdoptionsPage";
import AdminCareLogsPage from "./pages/admin/AdminCareLogsPage";
import AdminResultsPage from "./pages/admin/AdminResultsPage";
import AdminSuspensionsPage from "./pages/admin/AdminSuspensionsPage";
import AdminTicketsPage from "./pages/admin/AdminTicketsPage";
import AdminTreesPage from "./pages/admin/AdminTreesPage";
import AdminWishesPage from "./pages/admin/AdminWishesPage";
import AdminWorkersPage from "./pages/admin/AdminWorkersPage";
import MyTasksPage from "./pages/tasks/MyTasksPage";
import MyTicketsPage from "./pages/tickets/MyTicketsPage";
import TreeDetailPage from "./pages/trees/TreeDetailPage";
import TreeListPage from "./pages/trees/TreeListPage";
import WishesPage from "./pages/wishes/WishesPage";
import WorkerAreaPage from "./pages/worker/WorkerAreaPage";

/**
 * 路由表。
 *
 * 需要登入的頁面以 <RequireAuth> 包起來；限定角色的再加上 roles，
 * 權限不足時會顯示說明而不是直接導回首頁。
 */
/** /report?tree=<id> → /trees/<id>；/report → /trees */
function ReportRedirect() {
  const [params] = useSearchParams();
  const treeId = Number(params.get("tree"));
  return <Navigate to={treeId ? `/trees/${treeId}` : "/trees"} replace />;
}

export default function App() {
  return (
    <Routes>
      {/* 登入頁不套用 Layout，整頁置中 */}
      <Route path="login" element={<LoginPage />} />
      <Route path="register" element={<RegisterPage />} />

      <Route element={<Layout />}>
        {/* 公開 */}
        <Route index element={<Home />} />
        <Route path="trees" element={<TreeListPage />} />
        <Route path="trees/:treeId" element={<TreeDetailPage />} />

        {/* 一般使用者（維護人員與管理員同樣可用） */}
        {/* 問題回報改在路樹查詢 / 路樹詳情以對話框提出，舊網址導向路樹查詢或對應的路樹 */}
        <Route path="report" element={<ReportRedirect />} />
        <Route
          path="my/tickets"
          element={
            <RequireAuth>
              <MyTicketsPage />
            </RequireAuth>
          }
        />
        <Route
          path="my/adoptions"
          element={
            <RequireAuth>
              <MyAdoptionsPage />
            </RequireAuth>
          }
        />
        <Route
          path="my/tasks"
          element={
            <RequireAuth>
              <MyTasksPage />
            </RequireAuth>
          }
        />
        <Route
          path="profile"
          element={
            <RequireAuth>
              <ProfilePage />
            </RequireAuth>
          }
        />
        <Route
          path="wishes"
          element={
            <RequireAuth>
              <WishesPage />
            </RequireAuth>
          }
        />

        {/* 維護人員 */}
        <Route
          path="worker/area"
          element={
            <RequireAuth roles={["worker"]}>
              <WorkerAreaPage />
            </RequireAuth>
          }
        />
        {/* 種植工作已併入待辦工作，舊網址導向 /my/tasks */}
        <Route path="worker/planting" element={<Navigate to="/my/tasks" replace />} />

        {/* 管理員 */}
        <Route
          path="manage/tickets"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminTicketsPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/results"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminResultsPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/adoptions"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminAdoptionsPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/care-logs"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminCareLogsPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/suspensions"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminSuspensionsPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/wishes"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminWishesPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/workers"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminWorkersPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/users"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminUsersPage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/users/new"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminUserCreatePage />
            </RequireAuth>
          }
        />
        <Route
          path="manage/trees"
          element={
            <RequireAuth roles={["admin"]}>
              <AdminTreesPage />
            </RequireAuth>
          }
        />

        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
