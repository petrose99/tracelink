import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Static build with relative paths, so dist/ can be served from any directory with data/ overlaid.
// In dev, /api goes to the read-only graph API (server.py, 127.0.0.1 only).
// changeOrigin: the API refuses a Host that is not 127.0.0.1/localhost at its own port (421), so the
// proxy sends the target's host, not localhost:5173.
const apiPort = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.TRACELINK_API_PORT ?? "8000";

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { proxy: { "/api": { target: `http://127.0.0.1:${apiPort}`, changeOrigin: true } } },
  preview: { proxy: { "/api": { target: `http://127.0.0.1:${apiPort}`, changeOrigin: true } } },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 400 },
});
