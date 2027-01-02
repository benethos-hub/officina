import react from "@vitejs/plugin-react";
import { defaultClientConditions } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // A long text is formatted in a worker of the browser, which has no `document`. Under this
  // name a package gives the form that does without.
  resolve: { conditions: ["worker", ...defaultClientConditions] },
  server: {
    host: "127.0.0.1",
    // The icon lies with the pictures of the repository, outside this package.
    fs: { allow: [".", "../../assets"] },
    proxy: {
      // The server of Officina. Its WebSockets go the same way.
      "/api": { target: "http://127.0.0.1:8400", ws: true },
    },
  },
  test: { environment: "jsdom", setupFiles: ["src/setupTests.ts"] },
});
