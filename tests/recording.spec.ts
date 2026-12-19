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

test("exports skipped silence and the latest repeated voice on the backing timeline", async ({
  page,
}) => {
  const song = JSON.parse(readFileSync("public/catalog.json", "utf8"))[6];
  const rate = 48000;
  const backing = new Float32Array(rate * 10).fill(0.1);
  const wav = await encodeWave(new Float32Array(backing.length), rate, [
    backing,
    backing,
  ]).arrayBuffer();
  await page.route("**" + song.back.url, (route) => {
    const bytes = Buffer.from(wav);
    const range = route.request().headers().range;
    if (!range)
      return route.fulfill({
        contentType: "audio/wav",
        headers: { "Accept-Ranges": "bytes" },
        body: bytes,
      });
    const start = Number(/bytes=(\d+)-/.exec(range)?.[1] ?? 0);
    return route.fulfill({
      status: 206,
      contentType: "audio/wav",
      headers: {
        "Accept-Ranges": "bytes",
        "Content-Range": `bytes ${start}-${bytes.length - 1}/${bytes.length}`,
      },
      body: bytes.subarray(start),
    });
  });
  await page.addInitScript(() => {
    localStorage.setItem("ib.delay", "0");
    localStorage.setItem("ib.he", "false");
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const tone = context.createOscillator();
      const gain = context.createGain();
      const output = context.createMediaStreamDestination();
      tone.frequency.value = 440;
      gain.gain.value = 0.1;
      (window as any).testGain = gain;
      tone.connect(gain).connect(output);
      tone.start();
      return output.stream;
    };
  });
  await page.goto("/?song=" + song.id);
  await page.getByText("Start karaoke", { exact: true }).click();
  await page.getByText("Enable mic & sing", { exact: true }).click();
  const audio = page.locator(".game audio");
  const clock = () => audio.evaluate((el) => el.currentTime);
  await expect.poll(clock).toBeGreaterThan(1.4);
  const seek = page.getByRole("slider", { name: "Seek karaoke" });
  await seek.focus();
  await seek.press("ArrowRight");
  await expect.poll(clock).toBeGreaterThan(6.8);
  await seek.press("Home");
  await page.evaluate(() => {
    (window as any).testGain.gain.value = 0.4;
  });
  await expect.poll(clock).toBeGreaterThan(2.6);
  await page.getByRole("button", { name: "Finish and save" }).click();
  const download = async (name: string) => {
    const link = page.getByRole("link", { name, exact: true });
    await expect(link).toHaveAttribute("href", /^blob:/);
    const pending = page.waitForEvent("download");
    await link.click();
    return readFileSync(await (await pending).path());
  };
  const voice = await download("Vocals Only");
  const mix = await download("Full Mix");
  const rms = (file: Buffer, start: number, end: number, channels: number) => {
    let sum = 0;
    const first = Math.round(start * rate),
      last = Math.round(end * rate);
    for (let i = first; i < last; i++) {
      const sample = file.readInt16LE(44 + i * channels * 2) / 32767;
      sum += sample * sample;
    }
    return Math.sqrt(sum / (last - first));
  };
  expect(voice.length).toBeGreaterThan(44 + rate * 6 * 2);
  expect(rms(voice, 0.4, 1, 1)).toBeGreaterThan(0.2);
  expect(rms(voice, 1.8, 2.3, 1)).toBeGreaterThan(0.2);
  expect(rms(voice, 3.5, 4.5, 1)).toBeLessThan(0.005);
  expect(rms(mix, 3.5, 4.5, 2)).toBeGreaterThan(0.04);
  expect(rms(mix, 1.8, 2.3, 2)).toBeGreaterThan(rms(mix, 3.5, 4.5, 2) * 2);
});
