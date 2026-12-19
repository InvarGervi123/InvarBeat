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


test("highlight progression follows the visual reading order", async ({ page }) => {
  const catalog = JSON.parse(readFileSync("public/catalog.json", "utf8"));
  const song = catalog.find((item: { id: string }) => item.id === "cc7d6a60dd98");
  await page.route("**" + song.ref, (route) => route.fulfill({ json: {
    lines: [[2, 5, "שלום עולם עכשיו"], [6, 9, "Hello bright world"], [10, 13, "שלום Hello עולם"]],
    words: { 0: [[0, 2, 3], [1, 3, 4], [2, 4, 5]], 1: [[0, 6, 7], [1, 7, 8], [2, 8, 9]], 2: [[0, 10, 11], [1, 11, 12], [2, 12, 13]] },
    offset: song.offset,
  } }));
  await page.goto("/?song=" + song.id);
  const dialog = page.locator("dialog");
  const player = dialog.locator('audio[data-active="true"]');
  await dialog.getByRole("button", { name: "Play", exact: true }).click();
  await dialog.getByRole("button", { name: "Pause", exact: true }).click();
  const state = () => dialog.locator(".lyrics h2 .lyric-word").evaluateAll((words) => words.map((word) => ({
    x: word.getBoundingClientRect().x,
    progress: parseFloat((word as HTMLElement).style.getPropertyValue("--sung")),
  })));
  for (const [start, rtl] of [[2, true], [6, false], [10, true]] as const) {
    for (const [step, expected] of [[0.5, [50, 0, 0]], [1.5, [100, 50, 0]], [2.5, [100, 100, 50]]] as const) {
      await player.evaluate((audio, seconds) => { audio.currentTime = seconds; }, start + step + song.offset);
      await expect.poll(async () => (await state()).map((word) => Math.round(word.progress))).toEqual(expected);
      const words = await state();
      expect(rtl ? words[0].x > words[1].x : words[0].x < words[1].x).toBe(true);
      expect(rtl ? words[1].x > words[2].x : words[1].x < words[2].x).toBe(true);
    }
  }
});
