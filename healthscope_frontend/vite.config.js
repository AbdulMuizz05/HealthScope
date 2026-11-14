import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The backend only allows browser requests from http://localhost:5173 and :3000
// (see CORS_ORIGINS in its .env), so we pin the port and fail loudly if it is busy.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
});
