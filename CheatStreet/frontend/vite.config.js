import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Calls to /api are passed on to the Python backend while you develop.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
});
