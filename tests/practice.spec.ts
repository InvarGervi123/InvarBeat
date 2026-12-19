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

for (const delay of [0, 80]) {
  test(`pitch and scoring resume after seeks and loops at ${delay} ms`, async ({
    page,
  }) => {
    const [song] = JSON.parse(readFileSync("public/catalog.json", "utf8"));
    await page.route("**" + song.ref, (route) =>
      route.fulfill({
        json: {
          pitch: Array(8000).fill(69),
          lines: [[0, 300, "test"]],
          offset: song.offset,
        },
      }),
    );
    await page.addInitScript((latency) => {
      localStorage.setItem("ib.delay", String(latency));
      localStorage.setItem("ib.he", "false");
      navigator.mediaDevices.getUserMedia = async () => {
        const context = new AudioContext();
        await context.resume();
        const tone = context.createOscillator();
        const gain = context.createGain();
        const output = context.createMediaStreamDestination();
        tone.frequency.value = 440;
        gain.gain.value = 0.2;
        tone.connect(gain).connect(output);
        tone.start();
        return output.stream;
      };
    }, delay);
    await page.goto("/?song=" + song.id);
    await page.getByText("Start karaoke", { exact: true }).click();
    await page.getByText("Enable mic & sing", { exact: true }).click();
    await page.getByText("Audio diagnostics", { exact: true }).click();
    const audio = page.locator(".game audio");
    const seek = page.getByRole("slider", { name: "Seek karaoke" });
    const check = async () => {
      await expect(page.locator(".audio-diagnostics dd").nth(1)).toContainText(
        "440",
        { timeout: 4000 },
      );
      await expect(page.locator(".score-strip dd").nth(1)).toContainText("%", {
        timeout: 4000,
      });
      await expect
        .poll(
          () =>
            page
              .locator(".game canvas")
              .evaluate((canvas: HTMLCanvasElement) => {
                const pixels = canvas
                  .getContext("2d")!
                  .getImageData(0, 148, 300, 17).data;
                let white = 0;
                for (let i = 0; i < pixels.length; i += 4)
                  if (
                    pixels[i] > 240 &&
                    pixels[i + 1] > 240 &&
                    pixels[i + 2] > 240 &&
                    pixels[i + 3] > 200
                  )
                    white++;
                return white;
              }),
          { timeout: 4000 },
        )
        .toBeGreaterThan(5);
    };
    await check();
    await seek.focus();
    await seek.press("ArrowRight");
    await check();
    await seek.press("ArrowLeft");
    await check();
    await page.getByRole("button", { name: "Set A" }).click();
    const a = await audio.evaluate((el) => el.currentTime);
    await expect
      .poll(() => audio.evaluate((el) => el.currentTime))
      .toBeGreaterThan(a + 1.2);
    await page.getByRole("button", { name: "Set B" }).click();
    await expect
      .poll(() => audio.evaluate((el) => el.currentTime))
      .toBeLessThan(a + 0.7);
    await check();
  });
}

test("actual pitch stays level across reference changes and fits the vocal range", async ({
  page,
}) => {
  const [song] = JSON.parse(readFileSync("public/catalog.json", "utf8"));
  await page.route("**" + song.ref, (route) =>
    route.fulfill({
      json: {
        pitch: [
          ...Array(38).fill(69),
          ...Array(38).fill(81),
          ...Array(5000).fill(76),
        ],
        lines: [[0, 200, "test"]],
        offset: song.offset,
      },
    }),
  );
  await page.addInitScript(() => {
    localStorage.setItem("ib.he", "false");
    localStorage.setItem("ib.delay", "0");
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const tone = context.createOscillator();
      const gain = context.createGain();
      const output = context.createMediaStreamDestination();
      tone.frequency.value = 440;
      gain.gain.value = 0.2;
      (window as any).testTone = tone;
      tone.connect(gain).connect(output);
      tone.start();
      return output.stream;
    };
  });
  await page.goto("/?song=" + song.id);
  await page.getByText("Start karaoke", { exact: true }).click();
  await page.getByText("Enable mic & sing", { exact: true }).click();
  await page.getByText("Audio diagnostics", { exact: true }).click();
  const audio = page.locator(".game audio");
  const clock = () => audio.evaluate((el) => el.currentTime);
  await expect.poll(clock).toBeGreaterThan(2.4);
  await expect(page.locator(".score-strip dd").first()).toHaveText("100%");
  await expect.poll(clock).toBeGreaterThan(3.5);
  await expect(page.locator(".audio-diagnostics dd").nth(1)).toContainText(
    "440",
  );
  const white = (midi: number) =>
    page.locator(".game canvas").evaluate((canvas: HTMLCanvasElement, note) => {
      const y = Math.round(10 + ((100 - note) * 320) / 68);
      const pixels = canvas
        .getContext("2d")!
        .getImageData(200, y - 3, 100, 7).data;
      let count = 0;
      for (let i = 0; i < pixels.length; i += 4)
        if (
          pixels[i] > 240 &&
          pixels[i + 1] > 240 &&
          pixels[i + 2] > 240 &&
          pixels[i + 3] > 200
        )
          count++;
      return count;
    }, midi);
  await expect.poll(() => white(69)).toBeGreaterThan(50);
  expect(await white(81)).toBeLessThan(5);
  for (const hz of [80, 1000]) {
    await page.evaluate((value) => {
      (window as any).testTone.frequency.value = value;
    }, hz);
    const midi = 69 + 12 * Math.log2(hz / 440);
    await expect.poll(() => white(midi), { timeout: 4000 }).toBeGreaterThan(50);
  }
});
