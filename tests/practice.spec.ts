import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

for (const mobile of [false, true]) {
  test.describe(mobile ? "touch practice" : "desktop practice", () => {
    test.use(
      mobile
        ? {
            viewport: { width: 375, height: 700 },
            hasTouch: true,
            isMobile: true,
          }
        : {},
    );
    test("seeks, updates lyrics, loops and excludes practice from records", async ({
      page,
    }) => {
      const [song] = JSON.parse(readFileSync("public/catalog.json", "utf8"));
      await page.route("**" + song.ref, (route) =>
        route.fulfill({
          json: {
            pitch: [...Array(100).fill(0), ...Array(8000).fill(69)],
            lines: [[4, 14, "שלום practice"]],
            offset: song.offset,
          },
        }),
      );
      await page.context().grantPermissions(["microphone"]);
      await page.goto("/?song=" + song.id);
      await page.getByText("Start karaoke", { exact: true }).click();
      await page.getByText("Enable mic & sing", { exact: true }).click();
      const seek = page.getByRole("slider", { name: "Seek karaoke" });
      const player = page.locator(".game audio");
      const clock = () => player.evaluate((audio) => audio.currentTime);
      await expect(page.locator(".audio-diagnostics")).not.toHaveAttribute(
        "open",
      );
      await page.getByRole("button", { name: "Skip intro" }).click();
      await expect.poll(clock).toBeGreaterThan(3.5);
      await expect(page.locator(".lyrics h2")).toHaveText("שלום practice");
      await page.getByRole("button", { name: "Pause", exact: true }).click();
      if (mobile) {
        await seek.scrollIntoViewIfNeeded();
        const box = (await seek.boundingBox())!;
        await page.touchscreen.tap(
          box.x + box.width * 0.08,
          box.y + box.height / 2,
        );
        await expect.poll(clock).toBeGreaterThan(5);
      } else {
        await seek.focus();
        await seek.press("ArrowRight");
        await expect.poll(clock).toBeGreaterThan(8);
      }
      const a = await clock();
      await page.getByRole("button", { name: "Set A" }).click();
      await page.getByRole("button", { name: "Resume" }).click();
      const b = page.getByRole("button", { name: "Set B" });
      await expect(b).toBeEnabled();
      await b.click();
      await expect.poll(clock).toBeLessThan(a + 0.9);
      await page.getByRole("button", { name: "Clear loop" }).click();
      await page.getByRole("button", { name: "Finish and save" }).click();
      await expect(
        page.getByText("Incomplete performance", { exact: true }),
      ).toBeVisible();
      await expect(page.getByText("New personal best!")).toHaveCount(0);
      await expect(
        page.getByRole("link", { name: /Vocals only/i }),
      ).toBeVisible();
    });
  });
}
