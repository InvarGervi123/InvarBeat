import { test, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFileSync, mkdirSync } from "node:fs";

test("Studio drafts, configuration, preview, mobile RTL and recovery", async ({
  page,
  request,
}) => {
  test.setTimeout(90000);
  const child = spawn(
    process.env.PYTHON || "python",
    ["tests/studio-server.py"],
    {
      env: { ...process.env, PYTHONPATH: "." },
      stdio: ["pipe", "pipe", "inherit"],
    },
  );
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  try {
    const url = String((await once(child.stdout, "data"))[0]).trim();
    expect(
      (
        await request.post(url + "action", { data: { action: "undo" } })
      ).status(),
    ).toBe(403);
    await page.goto(url);
    const act = (key: string) =>
      page
        .locator('[data-act="' + key + '"]')
        .first()
        .click();
    const state = async () => await (await request.get(url + "state")).json();
    const saved = async () =>
      expect(page.locator("#saved")).toHaveText("Draft saved");
    await expect(page.locator(".stats")).toBeVisible();
    mkdirSync(".cache", { recursive: true });
    await page.screenshot({ path: ".cache/studio-desktop.png" });
    await act("go-settings");
    await page.locator("#accent").fill("#ee8932");
    await page.locator("#gate").fill("-39");
    await page.locator("#tolerance").fill("85");
    await saved();
    await expect.poll(async () => (await state()).config.values.gate).toBe(-39);
    expect((await state()).config.values.tolerance).toBe(85);
    const download = page.waitForEvent("download");
    await act("export");
    const file = await (await download).path();
    await act("undo");
    await expect(page.locator("#gate")).toHaveValue("-48");
    await act("redo");
    await expect(page.locator("#gate")).toHaveValue("-39");
    await page.locator("#gate").fill("-44");
    await saved();
    await page.locator("[data-upload=config]").setInputFiles(file!);
    await page.locator("dialog button[value=yes]").click();
    await expect(page.locator("#gate")).toHaveValue("-39");
    await page.locator("#live").check();
    const frame = page.frameLocator("iframe");
    await expect(frame.locator(".home-title")).toBeVisible();
    await expect
      .poll(() =>
        frame
          .locator("html")
          .evaluate((el) => el.style.getPropertyValue("--accent")),
      )
      .toBe("#ee8932");
    await act("go-artists");
    const artist = page
      .locator("[data-credit] input:not([type=checkbox])")
      .first();
    await artist.fill("Rehearsal");
    await act("rename");
    await page.locator("dialog button[value=yes]").click();
    await expect(page.locator("[data-credit=Rehearsal]")).toHaveCount(1);
    await act("undo");
    await expect(page.locator("[data-credit=Rehearsal]")).toHaveCount(0);
    await act("go-albums");
    await act("new");
    await page.locator("#title").fill("Disposable");
    await page.locator("#artist").fill("Artist");
    await act("create");
    await expect(page.locator("[data-upload=cover]")).toHaveCount(1);
    await page
      .locator("[data-upload=cover]")
      .setInputFiles({
        name: "cover.svg",
        mimeType: "image/svg+xml",
        buffer: Buffer.from(
          '<svg xmlns="http://www.w3.org/2000/svg"><circle r="10"/></svg>',
        ),
      });
    await expect(page.locator("#editor img")).toBeVisible();
    await act("go-import");
    const song = JSON.parse(readFileSync("public/catalog.json", "utf8"))[0];
    await page
      .locator("[data-upload=import]")
      .first()
      .setInputFiles("public" + song.original.url);
    await expect(page.locator("#status")).toContainText("Imported · 0");
    await act("go-songs");
    const original = await page.locator("#title").inputValue();
    await page.locator("#title").fill("");
    await saved();
    await act("go-release");
    await act("validate");
    await expect(page.locator("#status")).toContainText("Each song needs");
    await act("undo");
    await expect
      .poll(async () => (await state()).songs[0].title)
      .toBe(original);
    await act("validate");
    await expect(page.locator("#status")).toHaveText("OK");
    await act("lang");
    await act("theme");
    await page.setViewportSize({ width: 360, height: 800 });
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    for (const key of [
      "home",
      "albums",
      "artists",
      "songs",
      "import",
      "process",
      "settings",
      "release",
      "backups",
    ]) {
      await act("go-" + key);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        key,
      ).toBeLessThanOrEqual(360);
      if (key === "settings")
        await page.screenshot({ path: ".cache/studio-mobile.png" });
    }
    expect(errors).toEqual([]);
  } finally {
    child.stdin.end("\n");
  }
});
