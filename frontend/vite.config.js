import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Calls to /api go to the backend, so the screens need no backend address.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true, proxy: { "/api": "http://127.0.0.1:8000" } },
});
