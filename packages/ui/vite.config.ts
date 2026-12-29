import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    // The icon lies with the pictures of the repository, outside this package.
    fs: { allow: [".", "../../assets"] },
    proxy: {
      // The server of agent-xt. Its WebSockets go the same way.
      "/api": { target: "http://127.0.0.1:8400", ws: true },
    },
  },
  test: { environment: "jsdom", setupFiles: ["src/setupTests.ts"] },
});
