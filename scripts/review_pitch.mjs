/** Offline second opinion for Praat references. The importer pipes a mono
 * float32 vocal estimate at 16 kHz. This module is never bundled. */
import { readFileSync } from "node:fs";
import {
  detector,
  pitchObserver,
  PerformanceScore,
  frame,
} from "../src/core.ts";

const notes = JSON.parse(readFileSync(process.argv[2], "utf8"));
const pcm = readFileSync(0);
const samples = new Float32Array(
  pcm.buffer,
  pcm.byteOffset,
  pcm.byteLength / 4,
);
// Match the browser's 2048-sample window at 48 kHz.
const detect = detector(684);

function estimate(index, windowShift = 0) {
  const start = index * 640 + 320 - 342 + windowShift;
  if (start < 0 || start + 684 > samples.length) return 0;
  return detect(samples.subarray(start, start + 684), 16000);
}

function validate() {
  const scenarios = Object.fromEntries(
    [
      "earlierWindow",
      "laterWindow",
      "offKey",
      "late",
      "compensated",
      "noise",
      "silence",
    ].map((name) => [name, new PerformanceScore(notes)]),
  );
  const quiet = new Float32Array(684);
  let seed = 31;
  for (let i = 0; i < notes.length; i++) {
    // Use translated windows so validation does not simply repeat the reference filter.
    const pitch = estimate(i, 160);
    scenarios.earlierWindow.add(i, estimate(i, -160));
    scenarios.laterWindow.add(i, pitch);
    scenarios.offKey.add(i, pitch && pitch + 6);
    scenarios.late.add(i + 5, pitch);
    scenarios.compensated.add(frame((i + 5) * 0.04 + 0.02, 200), pitch);
    scenarios.noise.add(
      i,
      detect(
        quiet.map(
          () => (seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5,
        ),
        16000,
      ),
    );
    scenarios.silence.add(i, detect(quiet, 16000));
  }
  return Object.fromEntries(
    Object.entries(scenarios).map(([name, score]) => [
      name,
      score.grade().score,
    ]),
  );
}

/** Compare the live level gate and clock errors using the same residual and guide. */
function diagnose() {
  const observe = pitchObserver(684);
  const old = new PerformanceScore(notes);
  const live = new PerformanceScore(notes);
  const offsets = [-40, -20, 0, 20, 40, 80, 200].map((ms) => [
    ms,
    new PerformanceScore(notes),
  ]);
  let eligible = 0;
  let octaveDifferences = 0;
  let removed = 0;
  for (let i = 0; i < notes.length; i++) {
    const start = i * 640 + 320 - 342;
    if (!notes[i] || start < 0 || start + 684 > samples.length) continue;
    const window = samples.subarray(start, start + 684);
    const before = detect(window, 16000);
    const after = observe(window, 16000).midi;
    eligible++;
    if (before && Math.abs(Math.abs(before - notes[i]) - 12) <= 0.75)
      octaveDifferences++;
    if (before && !after) removed++;
    old.add(i, before);
    live.add(i, after);
    for (const [ms, score] of offsets) score.add(i, estimate(i, ms * 16));
  }
  return {
    eligible,
    octaveDifferences,
    removed,
    before: old.grade().score,
    after: live.grade().score,
    offsetsMs: Object.fromEntries(
      offsets.map(([ms, score]) => [ms, score.grade().score]),
    ),
  };
}

if (process.argv.includes("--diagnostics")) {
  process.stdout.write(JSON.stringify(diagnose()));
} else if (process.argv.includes("--validate")) {
  process.stdout.write(JSON.stringify(validate()));
} else {
  const reviewed = notes.map((note, index) => {
    if (!note) return 0;
    // A melody cue should survive small changes in the analysis-window position.
    const agrees = (shift) => {
      const pitch = estimate(index, shift);
      const delta = pitch - note;
      return pitch && Math.abs(delta - 12 * Math.round(delta / 12)) <= 0.75;
    };
    return agrees(0) && (agrees(-240) || agrees(240)) ? note : 0;
  });
  process.stdout.write(JSON.stringify(reviewed));
}
