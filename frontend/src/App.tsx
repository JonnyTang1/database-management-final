import type { ReactNode } from "react";
import { Route, Routes } from "react-router-dom";

import { RequireAuth } from "./auth";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import LoginPage from "./pages/LoginPage";
import NotFound from "./pages/NotFound";
import DashboardPage from "./pages/trees/DashboardPage";
import TasksPage from "./pages/trees/TasksPage";
import TreeDetailPage from "./pages/trees/TreeDetailPage";
import TreesPage from "./pages/trees/TreesPage";

const auth = (page: ReactNode) => <RequireAuth>{page}</RequireAuth>;

export default function App() {
  return (
    <Routes>
      {/* 登入頁不套用 Layout，整頁置中 */}
      <Route path="login" element={<LoginPage />} />
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="trees">
          <Route index element={auth(<DashboardPage />)} />
          <Route path="list" element={auth(<TreesPage />)} />
          <Route path="list/:id" element={auth(<TreeDetailPage />)} />
          <Route path="tasks" element={auth(<TasksPage />)} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
