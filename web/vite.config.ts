import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Relative base so the same build works on GitHub Pages and from the Python server.
export default defineConfig({
  base: "./",
  plugins: [react()],
  build: { outDir: "../crosscheck/static", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8000", "/recordings": "http://127.0.0.1:8000" } },
});
