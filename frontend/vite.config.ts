import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "../src/modeldock/web/dist", emptyOutDir: true, chunkSizeWarningLimit: 600,
    rollupOptions: { output: { manualChunks: { charts: ["recharts"] } } },
  },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"] },
  server: { port: 5173, strictPort: true, proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: true, ws: true } } },
});
