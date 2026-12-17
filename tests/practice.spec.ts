import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

for (const mobile of [false, true]) {
  test.describe(mobile ? "touch practice" : "desktop practice", () => {
    test.use(
      mobile
        ? {
            viewport: { width: 375, height: 540 },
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
      if (mobile) {
        const cdp = await page.context().newCDPSession(page);
        await cdp.send("Emulation.setAutoDarkModeOverride", { enabled: true });
        await page.goto("/");
        await expect(page.locator("html")).toHaveCSS(
          "color-scheme",
          "light only",
        );
        await expect(page.locator("html")).toHaveCSS(
          "background-color",
          "rgb(245, 245, 239)",
        );
        await page.getByRole("button", { name: "Toggle theme" }).click();
      }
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
      if (mobile) {
        await expect(page.locator(".game canvas")).toHaveCSS(
          "background-color",
          "rgb(0, 0, 0)",
        );
        await expect(page.locator(".lyrics h2")).toHaveCSS(
          "color",
          "rgb(255, 255, 255)",
        );
        await expect(page.locator(".karaoke-actions .primary")).toHaveCSS(
          "background-color",
          "rgb(168, 85, 247)",
        );
        await expect(
          page.getByRole("button", { name: "Finish and save" }),
        ).toBeInViewport({ ratio: 1 });
        expect(
          (await page.locator(".game canvas").boundingBox())!.height,
        ).toBeLessThan(100);
        await expect(page.getByRole("button", { name: "Set A" })).toBeHidden();
      }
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
      if (mobile) {
        await page
          .getByRole("button", { name: "Practice", exact: true })
          .click();
        await expect(
          page.getByRole("button", { name: "Practice", exact: true }),
        ).toHaveAttribute("aria-expanded", "true");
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
