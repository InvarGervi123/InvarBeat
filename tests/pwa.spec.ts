import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

test("Chrome can install the standalone app and the worker never caches music or release metadata", async ({
  page,
  context,
}) => {
  const media = JSON.parse(readFileSync("public/catalog.json", "utf8"))[0].back
    .url;
  const musicRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/songs/")) musicRequests.push(request.url());
  });
  await page.goto("/");
  await expect(page.locator(".song-row").first()).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => navigator.serviceWorker.controller?.state))
    .toBe("activated");

  const manifestLink = page.locator('link[rel="manifest"]');
  const path = (await manifestLink.getAttribute("href"))!;
  const manifest = await (await page.request.get(path)).json();
  expect(manifest.display).toBe("standalone");
  expect(manifest.start_url).toBe("/");
  for (const icon of manifest.icons) {
    const png = await (await page.request.get(icon.src)).body();
    expect(icon.sizes).toBe(png.readUInt32BE(16) + "x" + png.readUInt32BE(20));
  }
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute(
    "href",
    "/icon-192.png?v=1.3.1",
  );
  const devtools = await context.newCDPSession(page);
  // Playwright's isolated profiles are incognito, which disables the install UI.
  const { installabilityErrors } = await devtools.send(
    "Page.getInstallabilityErrors",
  );
  expect(
    installabilityErrors.filter((error) => error.errorId !== "in-incognito"),
  ).toEqual([]);
  expect(musicRequests).toEqual([]);

  const requested = page.waitForResponse((response) =>
    response.url().endsWith(media),
  );
  await page.evaluate(
    (path) => fetch(path, { headers: { Range: "bytes=0-15" } }),
    media,
  );
  const range = await requested;
  expect(range.fromServiceWorker()).toBe(false);
  expect(range.status()).toBe(206);

  const checked = page.waitForResponse((response) =>
    response.url().includes("version.json?pwa-test"),
  );
  await page.evaluate(() =>
    fetch("/version.json?pwa-test", { cache: "no-store" }),
  );
  expect((await checked).fromServiceWorker()).toBe(false);
  expect(await page.evaluate(() => caches.keys())).toEqual([]);

  await context.setOffline(true);
  expect((await page.reload())?.status()).toBe(503);
  await expect(
    page.getByText("Reconnect to the internet and reload to use InvarBeat."),
  ).toBeVisible();
  await context.setOffline(false);
  await page.reload();
  await expect(page.locator(".song-row").first()).toBeVisible();
});
