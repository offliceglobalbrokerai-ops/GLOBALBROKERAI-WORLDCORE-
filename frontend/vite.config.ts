import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/health": "http://127.0.0.1:8000",
      "/tasks": "http://127.0.0.1:8000",
      "/ai": "http://127.0.0.1:8000",
      "/kernel": "http://127.0.0.1:8000",
      "/plugins": "http://127.0.0.1:8000",
      "/auth": "http://127.0.0.1:8000",
      "/personal": "http://127.0.0.1:8000",
      "/business": "http://127.0.0.1:8000",
      "/organizations": "http://127.0.0.1:8000"
    }
  }
});
