/** Verify a candidate in a fresh browser without assuming specific labels or album sizes. */
import { chromium } from "@playwright/test";
import { preview } from "vite";
import { readFileSync } from "node:fs";
const server = await preview({ preview: { host: "127.0.0.1", port: 0 } });
let browser;
try {
  browser = await chromium.launch({
    channel: process.env.CHROME_CHANNEL || "chrome",
  });
  const page = await browser.newPage();
  const failures = [];
  page.on("pageerror", (e) => failures.push(e.message));
  const songs = JSON.parse(readFileSync("dist/catalog.json", "utf8")).filter(
    (s) => !s.hidden,
  );
  const url = server.resolvedUrls.local[0];
  for (const [width, rtl] of [
    [1280, false],
    [360, true],
  ]) {
    await page.setViewportSize({ width, height: 800 });
    await page.addInitScript(
      (flag) => localStorage.setItem("ib.he", String(flag)),
      rtl,
    );
    await page.goto(url + (songs.length ? "?song=" + songs[0].id : ""));
    await page.locator(songs.length ? "dialog h2" : ".home-title").waitFor();
    if (
      (await page.locator("html").getAttribute("dir")) !== (rtl ? "rtl" : "ltr")
    )
      throw Error("Language mismatch");
    if (
      await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth,
      )
    )
      throw Error("Horizontal overflow");
  }
  if (failures.length) throw Error(failures.join("\n"));
} finally {
  await browser?.close();
  await server.close();
}
