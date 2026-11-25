/**
 * 登入頁在 mock 模式下顯示的示範帳號。
 *
 * 獨立成一個小檔案，讓登入頁不必靜態 import 整個 mock server
 * （否則 VITE_USE_MOCK=0 建置時 mock 與種子資料仍會被打包進主程式）。
 */
export const DEMO_ACCOUNTS = [
  { email: "ming@example.com", password: "demo1234", label: "一般使用者（有認養樹木）" },
  { email: "yijun@example.com", password: "demo1234", label: "一般使用者（回報人）" },
  { email: "zhihao@example.com", password: "demo1234", label: "維護人員（自訂範圍）" },
  { email: "meiling@example.com", password: "demo1234", label: "維護人員（管理員指定範圍）" },
  { email: "admin@example.com", password: "demo1234", label: "管理員" },
];
