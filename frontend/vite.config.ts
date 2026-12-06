import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiPort = env.VITE_DEV_API_PORT || process.env.VITE_DEV_API_PORT || "5055";
  const apiTarget = env.VITE_API_URL?.replace(/\/$/, "") || `http://127.0.0.1:${apiPort}`;
  return {
    plugins: [react()],
    resolve: {
      alias: { "@": path.resolve(__dirname, "src") },
    },
    server: {
      port: 5173,
      proxy: {
            "/api": {
              target: apiTarget,
              changeOrigin: true,
            },
            "/broll-api": {
              target: apiTarget,
              changeOrigin: true,
            },
            "/broll-storage": {
              target: apiTarget,
              changeOrigin: true,
            },
          },
    },
  };
});
