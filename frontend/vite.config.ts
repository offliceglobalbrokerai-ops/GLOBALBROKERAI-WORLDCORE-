import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const apiProxy = {
  "/health": "http://127.0.0.1:8000",
  "/entitlements": "http://127.0.0.1:8000",
  "/tasks": "http://127.0.0.1:8000",
  "/ai": "http://127.0.0.1:8000",
  "/kernel": "http://127.0.0.1:8000",
  "/plugins": "http://127.0.0.1:8000",
  "/pico": "http://127.0.0.1:8000",
  "/intelligence": "http://127.0.0.1:8000",
  "/accounts": "http://127.0.0.1:8000",
  "/organizations": "http://127.0.0.1:8000"
};

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    proxy: apiProxy
  },
  preview: {
    host: "127.0.0.1",
    proxy: apiProxy
  }
});
