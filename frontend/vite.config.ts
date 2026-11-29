import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

export default defineConfig(({ mode }) => ({
  base: mode === "github-pages" ? "/GlucoSphere/" : "/",
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  server: {
    port: 5173,
    // Proxy in dev so the browser sees one origin and CORS never applies.
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
}));
