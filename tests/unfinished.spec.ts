import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { encodeWave } from "../src/recording.ts";

const songs = JSON.parse(readFileSync("public/catalog.json", "utf8"));
const albums = JSON.parse(readFileSync("public/albums.json", "utf8"));

test("early save grades and exports only the played prefix and keeps it out of personal bests", async ({
  page,
}) => {
  const song = songs[6];
  const audio = await encodeWave(
    new Float32Array(48000 * 6),
    48000,
  ).arrayBuffer();
  await page.route("**" + song.back.url, (route) =>
    route.fulfill({ contentType: "audio/wav", body: Buffer.from(audio) }),
  );
  await page.route("**" + song.ref, (route) =>
    route.fulfill({
      json: { pitch: Array(150).fill(69), lines: [], offset: 0 },
    }),
  );
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const destination = context.createMediaStreamDestination();
      const tone = context.createOscillator();
      tone.frequency.value = 220;
      tone.connect(destination);
      tone.start();
      return destination.stream;
    };
  });
  await page.goto("/?song=" + song.id);
  await page.getByText("Start karaoke", { exact: true }).click();
  await page.getByText("Enable mic & sing", { exact: true }).click();
  const player = page.locator(".game audio");
  await expect
    .poll(() => player.evaluate((a) => a.currentTime))
    .toBeGreaterThan(0.8);
  const diagnostics = page.locator(".audio-diagnostics");
  await diagnostics.getByText("Audio diagnostics", { exact: true }).click();
  await expect(diagnostics).toContainText("220.0 Hz");
  await expect(diagnostics).toContainText("440.0 Hz");
  const deviation = (label: string) =>
    diagnostics
      .locator("dl > div")
      .filter({ hasText: label })
      .locator("dd")
      .evaluate((node) => parseFloat(node.textContent ?? ""));
  expect(await deviation("Raw deviation")).toBeCloseTo(-1200, 0);
  expect(await deviation("Octave-folded deviation")).toBeCloseTo(0, 0);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  const paused = await player.evaluate((a) => a.currentTime);
  await page.waitForTimeout(250);
  expect(await player.evaluate((a) => a.currentTime)).toBeCloseTo(paused, 2);
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await expect
    .poll(() => player.evaluate((a) => a.currentTime))
    .toBeGreaterThan(1.4);
  await page
    .getByRole("button", { name: "Finish and save", exact: true })
    .click();
  await expect(
    page.getByText("Incomplete performance", { exact: true }),
  ).toBeVisible();
  const result = await page.evaluate(
    () => JSON.parse(localStorage.getItem("ib.history")!)[0],
  );
  expect(result.stoppedAt).toBeGreaterThan(1.4);
  expect(result.stoppedAt).toBeLessThan(3);
  expect(result.score).toBeGreaterThan(65);
  expect(result.record).toBe(false);
  for (const label of ["Vocals Only", "Full Mix"]) {
    const link = page.getByRole("link", { name: label, exact: true });
    await expect(link).toHaveAttribute("href", /^blob:/);
    const pending = page.waitForEvent("download");
    await link.click();
    const file = readFileSync(await (await pending).path());
    expect(
      file.readUInt32LE(40) / file.readUInt16LE(32) / file.readUInt32LE(24),
    ).toBeCloseTo(result.stoppedAt, 3);
  }
  await page.getByRole("button", { name: "My Records", exact: true }).click();
  await expect(page.locator(".entry")).toContainText("Incomplete");
  await expect(page.locator(".stats .panel").nth(1)).toContainText("—");
  await page
    .getByRole("button", { name: "Music Library", exact: true })
    .click();
  await page.getByRole("searchbox").fill(song.title);
  await page.locator(".song-row").click();
  await expect(page.locator("dialog")).not.toContainText(result.score + "%");
});

test("library displays separate album and artist credits and supports singles", async ({
  page,
}) => {
  await page.route("**/albums.json", (route) =>
    route.fulfill({
      json: [
        ...albums,
        { id: "fixture-album", title: "Second album", artist: "Album credits" },
      ],
    }),
  );
  const fixture = [
    ...songs,
    {
      ...songs[0],
      id: "single",
      title: "Standalone track",
      albumId: undefined,
    },
  ];
  fixture[1] = { ...fixture[1], albumId: "fixture-album" };
  await page.route("**/catalog.json", (route) =>
    route.fulfill({ json: fixture }),
  );
  await page.goto("/");
  await page
    .getByRole("button", { name: "Music Library", exact: true })
    .click();
  const library = page.locator("main");
  await expect(
    library.getByRole("heading", { name: albums[0].title, exact: true }),
  ).toBeVisible();
  await expect(
    library.getByRole("heading", { name: "Second album", exact: true }),
  ).toBeVisible();
  await expect(library.locator(".song-row")).toHaveCount(fixture.length);
  await page.getByLabel("Album", { exact: true }).selectOption("fixture-album");
  await expect(library.locator(".song-row")).toHaveCount(1);
  await expect(library.locator(".song-row")).toContainText(fixture[1].artist);
  await page.getByLabel("Album", { exact: true }).selectOption("-");
  await expect(library.locator(".song-row")).toHaveCount(1);
  await expect(library.locator(".song-row")).toContainText("Standalone track");
});
