/** Shared contracts and pure scoring rules. All times are seconds except the latency setting. */
import { PitchDetector } from "pitchy";
/** Immutable file retained for streaming and downloading under its original name. */
export interface Track {
  name: string;
  url: string;
  duration: number;
}
/** Missing reference means listen-only, even if two files are present. */
export interface Song {
  id: string;
  title: string;
  artist: string;
  art: number;
  original?: Track;
  back?: Track;
  ref?: string;
}
/** MIDI samples every 40 ms, zero for rests. Lyrics use the backing track's clock. */
export interface Reference {
  pitch: number[];
  lines: [number, number, string][];
  offset: number;
}
/** Percentages are stored independently so a record can be shared again offline. */
export interface Grade {
  pitch: number;
  timing: number;
  duration: number;
  score: number;
}
/** A completed take, including whether it set a record at the time. */
export interface Take extends Grade {
  id: string;
  date: string;
  record: boolean;
}
/** Read preferences safely when storage is blocked or corrupted. */
export function read<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem("ib." + key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
}
/** Report persistence failure so the UI can retain an in-memory score and warn the player. */
export function save(key: string, value: unknown) {
  try {
    localStorage.setItem("ib." + key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}
/** Return undefined for unplayed tracks. A genuine zero is a valid record. */
export function best(history: Take[], id: string) {
  return history.filter((t) => t.id === id).sort((a, b) => b.score - a.score)[0]
    ?.score;
}
/** Compare monotonic three-part releases. Ignore rollbacks and malformed versions. */
export function newer(next: string, current: string) {
  if (!/^\d+\.\d+\.\d+$/.test(next)) return false;
  const parts = current.split(".").map(Number);
  for (const [i, n] of next.split(".").map(Number).entries())
    if (n !== parts[i]) return n > parts[i];
  return false;
}
/** Reject quiet frames and weak periodicity before converting Hz to fractional MIDI. */
export function detector(size: number) {
  const d = PitchDetector.forFloat32Array(size);
  d.minVolumeDecibels = -42;
  return (samples: Float32Array, rate: number) => {
    const [hz, clarity] = d.findPitch(samples, rate);
    return hz >= 70 && hz < 1100 && clarity >= 0.9
      ? 69 + 12 * Math.log2(hz / 440)
      : 0;
  };
}
/** Compare against the sound that prompted the sample, accounting for input/output delay. */
export function frame(seconds: number, latency: number) {
  return Math.floor((seconds - latency / 1000) / 0.04);
}
/** Fold differences into the nearest octave. A quarter-tone is fully in tune, two semitones miss. */
function affinity(a: number, b: number) {
  const delta = Math.abs(a - b) % 12;
  return Math.max(0, Math.min(1, (2 - Math.min(delta, 12 - delta)) / 1.5));
}
/** One vote per backing frame regardless of display refresh rate. Unobserved frames
 * remain misses. Timing measures first voiced attack per note, duration its voiced
 * coverage. A wrong but periodic note can earn rhythm credit, silence earns none. */
export class PerformanceScore {
  private heard: Float32Array;
  private notes: number[];
  constructor(notes: number[]) {
    this.notes = notes;
    this.heard = new Float32Array(notes.length);
  }
  /** Keep the latest voiced observation within a frame. Never fill missed frames. */
  add(index: number, midi: number) {
    if (this.notes[index] && midi) this.heard[index] = midi;
  }
  /** Grade only elapsed frames for live feedback and the whole reference at song end. */
  grade(end = this.notes.length): Grade {
    let sum = 0,
      total = 0,
      attacks = 0,
      count = 0,
      coverage = 0;
    const limit = Math.min(end, this.notes.length);
    for (let i = 0; i < limit;) {
      const n = this.notes[i];
      if (!n) {
        i++;
        continue;
      }
      const first = i;
      let voiced = 0;
      while (i < limit && this.notes[i] === n) {
        const actual = this.heard[i];
        if (actual) {
          if (!voiced) attacks += Math.max(0, 1 - (i - first) / 5);
          voiced++;
          sum += affinity(actual, n);
        }
        total++;
        i++;
      }
      coverage += voiced / (i - first);
      count++;
    }
    const pitch = Math.round((100 * sum) / (total || 1)),
      timing = Math.round((100 * attacks) / (count || 1)),
      duration = Math.round((100 * coverage) / (count || 1));
    return {
      pitch,
      timing,
      duration,
      score: Math.round(0.6 * pitch + 0.3 * timing + 0.1 * duration),
    };
  }
}
