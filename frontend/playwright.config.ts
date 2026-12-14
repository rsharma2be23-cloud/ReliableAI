import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";

const hosted = process.env.CI === "true" && process.env.RELIABLEAI_CI_STACK === "1";
const windows = process.platform === "win32";
const python = windows ? "..\\backend\\.venv\\Scripts\\python.exe" : "../backend/.venv/bin/python";
const api = "http://127.0.0.1:18743";
const baseURL = hosted ? "http://127.0.0.1:8080" : "http://127.0.0.1:15178";

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results/" + Date.now(),
  workers: 1,
  reporter: "list",
  timeout: 45000,
  use: {
    baseURL,
    reducedMotion: "reduce",
    channel: windows && existsSync("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe") ? "msedge" : undefined,
  },
  webServer: hosted ? undefined : [
    {
      command: python + " ../scripts/browser_demo.py",
      env: { PYTHONPATH: "../backend/src", OPENAI_API_KEY: "", RELIABLEAI_DATABASE_URL: "", RELIABLEAI_LLM_PROVIDER: "fake" },
      url: api + "/ready",
      timeout: 60000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 15178 --strictPort",
      env: { RELIABLEAI_BACKEND_PROXY_URL: api, VITE_RELIABLEAI_API_BASE_URL: "" },
      url: baseURL,
    },
  ],
});
