import react from "@vitejs/plugin-react";
import { defaultClientConditions } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // A long text is formatted in a worker of the browser, which has no `document`. Under this
  // name a package gives the form that does without.
  resolve: { conditions: ["worker", ...defaultClientConditions] },
  // The build takes the comments with the licences out of the scripts. So it writes the
  // licence of each package in them into a file of its own, ".vite/license.md".
  build: { license: true },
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
