/** Deterministic input fixtures are restricted to tests. */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  detector,
  pitchObserver,
  pitchDeviation,
  PerformanceScore,
  frame,
  newer,
  best,
  save,
  read,
} from "../src/core.ts";
const detect = detector(4096);
function tone(hz: number) {
  return Float32Array.from(
    { length: 4096 },
    (_, i) => 0.3 * Math.sin((i * 2 * Math.PI * hz) / 48000),
  );
}
test("periodic signal, silence, seeded broadband noise", () => {
  assert.ok(Math.abs(detect(tone(440), 48000) - 69) < 0.02);
  assert.equal(detect(tone(0), 48000), 0);
  let seed = 12;
  assert.equal(
    detect(
      tone(0).map(
        () => (seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5,
      ),
      48000,
    ),
    0,
  );
});
test("rests, octave folding, latency and silent frames", () => {
  const score = new PerformanceScore([0, 69, 69, 69, 69, 0]);
  score.add(0, 55);
  assert.equal(score.grade().score, 0);
  for (let i = 1; i < 5; i++)
    score.add(frame(0.04 * i + 0.125, 120), detect(tone(220), 48000));
  assert.equal(score.grade().score, 100);
  score.add(1, 60);
  assert.equal(score.grade().score, 77);
});
test("late onset and sustain", () => {
  const s = new PerformanceScore([60, 60, 60, 60]);
  s.add(2, 60);
  s.add(3, 60);
  assert.deepEqual(s.grade(), {
    pitch: 50,
    timing: 60,
    duration: 50,
    score: 53,
  });
});
test("release comparison", () => {
  assert.ok(newer("1.10.0", "1.9.9"));
  for (const v of ["1.2.0", "1.1.9", "invalid"]) assert.ok(!newer(v, "1.2.0"));
});
test("history round trip", () => {
  const store = new Map();
  Object.assign(globalThis, {
    localStorage: {
      setItem: store.set.bind(store),
      getItem: store.get.bind(store),
    },
  });
  assert.ok(
    save("takes", [
      { id: "one", score: 64 },
      { id: "one", score: 82 },
    ]),
  );
  assert.equal(best(read("takes", []), "one"), 82);
});

test("voiced wrong notes earn no timing or sustain credit", () => {
  const score = new PerformanceScore([0, 69, 69, 69, 0]);
  assert.equal(score.recent(1), null);
  for (let i = 1; i <= 3; i++)
    score.add(i, detect(tone(440 * 2 ** (3 / 12)), 48000));
  assert.equal(score.recent(4), 0);
  assert.deepEqual(score.grade(), {
    pitch: 0,
    timing: 0,
    duration: 0,
    score: 0,
  });
});

test("live observation rejects tiny periodic signals and explains octave folding", () => {
  const observe = pitchObserver(2048);
  const quiet = tone(440)
    .slice(0, 2048)
    .map((sample) => sample * 0.001);
  assert.ok(detector(2048)(quiet, 48000) > 0);
  const rejected = observe(quiet, 48000);
  assert.equal(rejected.rejection, "level");
  assert.equal(rejected.midi, 0);
  assert.ok(Math.abs(rejected.hz - 440) < 1);
  const accepted = observe(tone(220).slice(0, 2048), 48000);
  assert.ok(Math.abs(accepted.midi - 57) < 0.02);
  assert.deepEqual(pitchDeviation(57, 69), { raw: -1200, folded: 0 });
});

test("published tolerance retains meaningful semitone discrimination", () => {
  for (const [cents, score] of [
    [50, 100],
    [75, 70],
    [100, 30],
    [125, 0],
    [1200, 100],
  ]) {
    const performance = new PerformanceScore(Array(25).fill(69));
    for (let i = 0; i < 25; i++) performance.add(i, 69 + cents / 100);
    assert.equal(performance.grade().score, score);
  }
});

test("custom scoring and input rejection remain independent", () => {
  const rules = {
    attack: 80,
    tolerance: 100,
    pitchWeight: 1,
    durationWeight: 0,
    timingWeight: 0,
  };
  const performance = new PerformanceScore([69, 69], rules);
  performance.add(1, 70);
  assert.deepEqual(performance.grade(), {
    score: 50,
    pitch: 50,
    timing: 50,
    duration: 50,
  });
  const quiet = tone(440).map((x) => x * 0.1);
  assert.equal(pitchObserver(4096, -25)(quiet, 48000).rejection, "level");
  assert.ok(pitchObserver(4096, -48)(quiet, 48000).midi);
});
