import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

test("mixed lyric words follow pause, seeking and original-to-backing switches", async ({
  page,
}) => {
  const catalog = JSON.parse(readFileSync("public/catalog.json", "utf8"));
  const song = catalog.find(
    (item: { id: string }) => item.id === "cc7d6a60dd98",
  );
  await page.route("**" + song.ref, (route) =>
    route.fulfill({
      json: {
        lines: [
          [4, 6, "שלום Hello!"],
          [6, 7, "Bye להתראות"],
        ],
        words: { 0: [[0, 4, 4.6]], 1: [[0, 5.8, 6.3]] },
        estimatedWords: { 0: [[1, 4.6, 6]] },
        offset: song.offset,
      },
    }),
  );
  await page.goto("/?song=" + song.id);
  const dialog = page.locator("dialog");
  const player = dialog.locator('audio[data-active="true"]');
  await dialog.getByRole("button", { name: "Play", exact: true }).click();
  await dialog.getByRole("button", { name: "Pause", exact: true }).click();
  await player.evaluate((audio, seconds) => {
    audio.currentTime = seconds;
  }, 4.3 + song.offset);
  const hebrew = dialog.locator(".lyric-word").nth(0);
  const english = dialog.locator(".lyric-word").nth(1);
  const percent = () =>
    hebrew.evaluate((el) => parseFloat(el.style.getPropertyValue("--sung")));
  await expect(dialog.locator(".lyrics h2")).toHaveText("שלום Hello!");
  await expect(hebrew).toHaveCSS("direction", "rtl");
  await expect(english).toHaveCSS("direction", "ltr");
  await expect(hebrew).toHaveCSS("display", "inline-block");
  await expect(english).toHaveCSS("display", "inline-block");
  await expect(hebrew).toHaveCSS("background-image", /to left/);
  await expect(english).toHaveCSS("background-image", /to right/);
  await expect(hebrew).toHaveAttribute("data-timing", "aligned");
  await expect(english).toHaveAttribute("data-timing", "estimated");
  await expect(english).toHaveCSS("text-decoration-style", "dashed");
  await expect.poll(percent).toBeCloseTo(50, 0);
  await dialog
    .getByRole("button", { name: "Instrumental", exact: true })
    .click();
  await expect(
    dialog.getByRole("button", { name: "Instrumental", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect.poll(percent).toBeCloseTo(50, 0);
  await player.evaluate((audio) => {
    audio.currentTime = 5;
  });
  await expect.poll(percent).toBe(100);
  const englishPercent = () =>
    english.evaluate((el) => parseFloat(el.style.getPropertyValue("--sung")));
  await expect.poll(englishPercent).toBeCloseTo(28.57, 1);
  await dialog.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(englishPercent).toBeGreaterThan(35);
  await dialog.getByRole("button", { name: "Pause", exact: true }).click();
  await player.evaluate((audio) => {
    audio.currentTime = 5.9;
  });
  await expect(dialog.locator(".lyrics h2")).toHaveText([
    "שלום Hello!",
    "Bye להתראות",
  ]);
  const farewell = dialog.locator(".lyric-word").filter({ hasText: "להתראות" });
  await expect(farewell).toHaveAttribute("data-timing", "estimated");
  await player.evaluate((audio) => {
    audio.currentTime = 6.65;
  });
  await expect(dialog.locator(".lyrics h2")).toHaveText("Bye להתראות");
  await expect
    .poll(() =>
      farewell.evaluate((el) =>
        parseFloat(el.style.getPropertyValue("--sung")),
      ),
    )
    .toBeCloseTo(50, 0);
  await player.evaluate((audio) => {
    audio.currentTime = 4.3;
  });
  await expect.poll(percent).toBeCloseTo(50, 0);
});
