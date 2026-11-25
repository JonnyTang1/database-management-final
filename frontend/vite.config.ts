import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite proxies backend routes to Django so the SPA and API
// share one origin (same as production behind nginx) — no CORS needed.
const backend = process.env.VITE_BACKEND_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    // changeOrigin: false keeps the browser's Host (localhost:5173) so Django's
    // CSRF Origin check matches; the string shorthand would rewrite it to the backend.
    proxy: {
      "/api": { target: backend, changeOrigin: false },
      "/admin": { target: backend, changeOrigin: false },
      "/static": { target: backend, changeOrigin: false },
      "/media": { target: backend, changeOrigin: false },
    },
  },
});
