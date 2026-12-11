import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The Flask API runs on 127.0.0.1:5001 (see backend/README.md); requests to /api are forwarded there.
const API = process.env.VITE_API_PROXY || "http://127.0.0.1:5001";

export default defineConfig({
  plugins: [react()],
  build: { rollupOptions: { output: { manualChunks: { charts: ["recharts"], react: ["react", "react-dom", "react-router-dom"] } } } },
  server: { port: 5173, proxy: { "/api": { target: API, changeOrigin: true } } },
  test: { environment: "jsdom", globals: true, setupFiles: "./src/test-setup.js" },
});
