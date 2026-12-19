/** Real production assets, isolated Chromium contexts, no physical mic needed. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
const songs = JSON.parse(readFileSync("public/catalog.json", "utf8"));

test("responsive library, RTL, aliases, streams and downloads", async ({
  page,
}) => {
  const media: string[] = [];
  page.on("request", (r) => {
    if (r.url().endsWith(".mp3")) media.push(r.url());
  });
  await page.goto("/");
  await expect(page.locator(".card")).toHaveCount(5);
  for (const width of [320, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 820 });
    for (const dir of ["rtl", "ltr"]) {
      await page.locator(".utility button").first().click();
      await expect(page.locator("html")).toHaveAttribute("dir", dir);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
    }
  }
  await page
    .getByRole("button", { name: "Music Library", exact: true })
    .click();
  await expect(page.locator(".card")).toHaveCount(23);
  await page.getByRole("searchbox").fill("toxic");
  await page.locator(".card").click();
  await expect(page.locator("dialog h2")).toHaveText("INVAR");
  expect(media).toHaveLength(0);
  for (const variant of ["Original", "Instrumental"]) {
    await page.getByText(variant, { exact: true }).click();
    await page.getByLabel("Play", { exact: true }).click();
    await expect
      .poll(() =>
        page
          .locator('dialog audio[data-active="true"]')
          .evaluate((a) => a.currentTime),
      )
      .toBeGreaterThan(0.05);
    await page.getByLabel("Pause", { exact: true }).click();
    const download = page.waitForEvent("download");
    await page.locator("dialog a").click();
    expect((await download).suggestedFilename()).toContain(
      variant === "Original" ? "INVAR" : "TOXIC",
    );
  }
});
test("complete take with browser test audio, pause, retry, PNG and history", async ({
  page,
  context,
}) => {
  await context.grantPermissions([
    "microphone",
    "clipboard-read",
    "clipboard-write",
  ]);
  await page.goto("/?song=" + songs[6].id);
  await page.getByText("Start karaoke").click();
  await page.getByText("Enable mic & sing").click();
  await page.getByText("Pause", { exact: true }).click();
  await page.getByText("Resume").click();
  await page.getByText("Restart").click();
  await expect(page.locator(".game canvas")).toBeVisible();
  await page.locator("audio").evaluate((a) => (a.playbackRate = 4));
  await expect(page.locator(".result")).toBeVisible({ timeout: 20000 });
  const download = page.waitForEvent("download");
  await page.getByText("PNG").click();
  expect(
    readFileSync(await (await download).path())
      .subarray(1, 4)
      .toString(),
  ).toBe("PNG");
  await page.getByText("Copy text").click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain(
    songs[6].title,
  );
  await page.reload();
  await page.getByRole("button", { name: "My Records", exact: true }).click();
  await expect(page.locator(".entry")).toHaveCount(1);
  await page.locator(".entry").click();
  await expect(page.locator(".result")).toBeVisible();
});
test("denied microphone is recoverable", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException("Denied", "NotAllowedError");
    };
  });
  await page.goto("/?song=" + songs[0].id);
  await page.getByText("Start karaoke").click();
  await page.getByText("Enable mic & sing").click();
  await expect(page.getByText(/Allow microphone/)).toBeVisible();
  await page.getByText("Exit").click();
  await expect(page.locator(".card")).toHaveCount(23);
});

test("update waits for play to end and uses the verified release HTML", async ({
  page,
  context,
}) => {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "serviceWorker", {
      value: {
        register: async () => {},
        getRegistration: async () => undefined,
      },
    }),
  );
  await context.grantPermissions(["microphone"]);
  const { version: current } = JSON.parse(
    readFileSync("public/version.json", "utf8"),
  );
  const parts = current.split(".");
  const next = [parts[0], parts[1], Number(parts[2]) + 1].join(".");
  let available = false;
  await page.route("**/version.json?*", (route) =>
    route.fulfill({
      json: { version: available ? next : current },
    }),
  );
  await page.route("**/releases/" + next + "/index.html", (route) =>
    route.fulfill({
      contentType: "text/html",
      body:
        '<meta name="invarbeat-release" content="' +
        next +
        '"><p>New bundle</p>',
    }),
  );
  await page.goto("/?song=" + songs[1].id);
  await page.evaluate(() => localStorage.setItem("ib.delay", "95"));
  await page.getByText("Start karaoke").click();
  await page.getByText("Enable mic & sing").click();
  await expect(
    page.getByRole("button", { name: "Pause", exact: true }),
  ).toBeVisible();
  available = true;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await page.waitForTimeout(5200);
  await expect(page.locator("aside")).toHaveCount(0);
  await page.getByRole("button", { name: "Finish and save" }).click();
  await expect(
    page.getByText("Incomplete performance", { exact: true }),
  ).toBeVisible();
  await expect(page.locator("aside")).toHaveCount(0);
  await page.getByRole("button", { name: "Home", exact: true }).click();
  await expect(page.locator("aside")).toContainText(next);
  await expect(page.getByText("New bundle")).toBeVisible({ timeout: 9000 });
  expect(await page.evaluate(() => localStorage.getItem("ib.delay"))).toBe(
    "95",
  );
});

test("switch mixes on the aligned clock while playing and paused", async ({
  page,
}) => {
  const song = songs.find((song) => song.offset > 22);
  await page.goto("/?song=" + song.id);
  const active = page.locator('dialog audio[data-active="true"]');
  await page.getByLabel("Play", { exact: true }).click();
  await expect
    .poll(() => active.evaluate((a) => a.currentTime))
    .toBeGreaterThan(0.1);
  await active.evaluate((a, time) => (a.currentTime = time), song.offset + 35);
  await page.getByLabel("Volume").fill(".37");
  await page.getByText("Instrumental", { exact: true }).click();
  await expect(page.getByText("Instrumental", { exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  let state = await active.evaluate((a) => ({
    time: a.currentTime,
    paused: a.paused,
    volume: a.volume,
  }));
  expect(state.time).toBeGreaterThanOrEqual(34.8);
  expect(state.time).toBeLessThan(37);
  expect(state.paused).toBe(false);
  expect(state.volume).toBeCloseTo(0.37);
  await page.getByLabel("Pause", { exact: true }).click();
  const position = await active.evaluate((a) => a.currentTime);
  await page.getByText("Original", { exact: true }).click();
  await expect(page.getByText("Original", { exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  state = await active.evaluate((a) => ({
    time: a.currentTime,
    paused: a.paused,
    volume: a.volume,
  }));
  expect(state.time).toBeCloseTo(position + song.offset, 1);
  expect(state.paused).toBe(true);
  expect(state.volume).toBeCloseTo(0.37);
});

test("edit and export a Hebrew cue without changing the shipped lyrics", async ({
  page,
}) => {
  await page.goto("/?song=cc7d6a60dd98");
  await page.getByRole("button", { name: "Edit lyrics" }).click();
  await page.getByLabel("Lyrics", { exact: true }).first().fill("תיקון לבדיקה");
  await page.getByText("Save on device").click();
  await expect(page.getByText("Saved on this device.")).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByText("Export corrections").click();
  const correction = JSON.parse(
    readFileSync(await (await download).path(), "utf8"),
  );
  expect(correction.lines[0][2]).toBe("תיקון לבדיקה");
  await page.reload();
  await page.getByRole("button", { name: "Edit lyrics" }).click();
  await expect(page.getByLabel("Lyrics", { exact: true }).first()).toHaveValue(
    "תיקון לבדיקה",
  );
});
