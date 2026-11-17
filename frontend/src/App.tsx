import { Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import Home from "./pages/Home";
import LoginPage from "./pages/LoginPage";
import NotFound from "./pages/NotFound";

// 需要登入的頁面以 <RequireAuth>（見 ./auth）包起來，例如：
//   <Route path="xxx" element={<RequireAuth><XxxPage /></RequireAuth>} />
export default function App() {
  return (
    <Routes>
      {/* 登入頁不套用 Layout，整頁置中 */}
      <Route path="login" element={<LoginPage />} />
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
