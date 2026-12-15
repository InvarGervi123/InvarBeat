/** Run against the production preview, never the development server. */
import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  testMatch: "*.spec.ts",
  timeout: 40000,
  use: {
    baseURL: "http://localhost:4173",
    channel: process.env.CHROME_CHANNEL || "chrome",
    launchOptions: { args: ["--use-fake-device-for-media-stream"] },
  },
  webServer: {
    command: "npm run preview -- --port 4173 --strictPort",
    url: "http://localhost:4173",
    reuseExistingServer: true,
  },
});
