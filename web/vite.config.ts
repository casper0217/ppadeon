import { defineConfig } from "vite";

export default defineConfig({
  build: { outDir: "build24" },
  server: {
    host: "127.0.0.1",
    proxy: { "/api": { target: "http://127.0.0.1:8715", changeOrigin: false } },
  },
});
