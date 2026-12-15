/** Exercise the production recorder against a controlled microphone and backing. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { encodeWave } from "../src/recording.ts";

test("records two playback intervals and downloads aligned local WAV files", async ({
  page,
}) => {
  const song = JSON.parse(readFileSync("public/catalog.json", "utf8"))[6];
  const rate = 48000;
  const frames = rate * 3;
  const left = new Float32Array(frames);
  const right = new Float32Array(frames);
  left.fill(0.25, 0.25 * rate, 0.4 * rate);
  right.fill(-0.25, 0.25 * rate, 0.4 * rate);
  const backing = await encodeWave(new Float32Array(frames), rate, [
    left,
    right,
  ]).arrayBuffer();
  await page.route("**" + song.back.url, (route) =>
    route.fulfill({
      contentType: "audio/wav",
      body: Buffer.from(backing),
    }),
  );
  const writes: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "GET" && request.method() !== "HEAD")
      writes.push(request.url());
  });

  await page.addInitScript(() => {
    localStorage.setItem("ib.delay", "160");
    localStorage.setItem("ib.he", "true");
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const tone = context.createOscillator();
      const gain = context.createGain();
      const destination = context.createMediaStreamDestination();
      tone.connect(gain).connect(destination);
      tone.frequency.value = 318;
      tone.start();
      gain.gain.value = 0;
      const pulse = (delay: number) => {
        const time = context.currentTime + delay;
        gain.gain.setValueAtTime(0.42, time);
        gain.gain.setValueAtTime(0, time + 0.13);
      };
      document.addEventListener("playing", () => pulse(0.25 + 0.16), true);
      // This deliberately records a pulse during the user's pause on the source
      // stream. It must never appear in either exported track.
      document.addEventListener("pause", () => pulse(0.3), true);
      return destination.stream;
    };
  });

  await page.goto("/?song=" + song.id);
  await page.getByText("התחלת קריוקי").click();
  await page.getByText("הפעלת מיקרופון ושירה").click();
  const audio = page.locator(".game audio");
  await expect
    .poll(() => audio.evaluate((a) => a.currentTime))
    .toBeGreaterThan(0.85);
  await page.getByRole("button", { name: "השהיה", exact: true }).click();
  const pausedAt = await audio.evaluate((a) => a.currentTime);
  await page.waitForTimeout(650);
  await page.getByRole("button", { name: "המשך", exact: true }).click();

  async function download(name: string) {
    const link = page.getByRole("link", { name, exact: true });
    await expect(link).toHaveAttribute("href", /^blob:/);
    const pending = page.waitForEvent("download");
    await link.click();
    return readFileSync(await (await pending).path());
  }

  const vocals = await download("שירה בלבד");
  const mix = await download("מיקס מלא");
  expect(vocals.toString("ascii", 0, 4)).toBe("RIFF");
  expect(vocals.readUInt16LE(22)).toBe(1);
  expect(mix.readUInt16LE(22)).toBe(2);
  expect(vocals.readUInt32LE(24)).toBe(rate);
  expect(vocals.length).toBe(44 + frames * 2);
  expect(mix.length).toBe(44 + frames * 4);
  const peak = (file: Buffer, start: number, end: number, channels = 1) => {
    let value = 0;
    for (let i = Math.round(start * rate); i < Math.round(end * rate); i++)
      value = Math.max(
        value,
        Math.abs(file.readInt16LE(44 + i * channels * 2)),
      );
    return value;
  };
  expect(peak(vocals, 0.28, 0.33)).toBeGreaterThan(3000);
  expect(peak(vocals, 0, 0.19)).toBeLessThan(500);
  expect(peak(vocals, pausedAt + 0.28, pausedAt + 0.33)).toBeGreaterThan(3000);
  expect(peak(vocals, pausedAt - 0.16, pausedAt + 0.13)).toBeLessThan(500);
  expect(peak(mix, 0.28, 0.33, 2)).toBeGreaterThan(5000);
  expect(writes).toEqual([]);

  await page.reload();
  await page.getByRole("button", { name: "השיאים שלי", exact: true }).click();
  await page.locator(".entry").click();
  await expect(page.getByText("שירה בלבד", { exact: true })).toHaveCount(0);
});

test("full mix preserves stereo and scales simultaneous peaks without clipping", async () => {
  const wave = await encodeWave(new Float32Array([1, 0.5, -1]), 48000, [
    new Float32Array([1, 0.5, -1]),
    new Float32Array([0, 0, 1]),
  ]).arrayBuffer();
  const pcm = new DataView(wave);
  const peak = pcm.getInt16(44, true);
  expect(peak).toBeCloseTo(32767 * 0.98, -1);
  expect(pcm.getInt16(46, true)).toBeCloseTo(peak / 2, -1);
  expect(pcm.getInt16(48, true)).toBeCloseTo(peak / 2, -1);
  expect(pcm.getInt16(52, true)).toBe(-peak);
  expect(pcm.getInt16(54, true)).toBe(0);
});
