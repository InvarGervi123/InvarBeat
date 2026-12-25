/** Shared contracts and pure scoring rules. All times are seconds except the latency setting. */
import { PitchDetector } from "pitchy";
/** Immutable file retained for streaming and downloading under its original name. */
export interface Track {
  name: string;
  url: string;
  duration: number;
}
/** Collection metadata is independent of the credits on individual tracks. */
export interface Album {
  id: string;
  title: string;
  artist: string;
  artwork?: string;
}
/** Missing reference means listen-only, even if two files are present. */
export interface Song {
  id: string;
  title: string;
  artist: string;
  art: number;
  artwork?: string;
  featured?: boolean;
  category?: string;
  hidden?: boolean;
  listenOnly?: boolean;
  albumId?: string;
  original?: Track;
  back?: Track;
  ref?: string;
  /** Original clock minus backing clock, in seconds. */
  offset?: number;
}
/** Index in the original cue's whitespace tokens, backing-clock bounds and optional reviewed phoneme anchors. */
export type WordTiming = [
  index: number,
  start: number,
  end: number,
  phonemes?: [seconds: number, fraction: number][],
];
/** MIDI samples every 40 ms, zero for rests. Lyrics use the backing track's clock. */
export interface Reference {
  pitch: number[];
  lines: [number, number, string][];
  /** Published alignment anchors, including manually reviewed timings. */
  words?: Record<number, WordTiming[]>;
  /** Display-only estimates for tokens without published anchors. */
  estimatedWords?: Record<number, WordTiming[]>;
  /** Closed timing rows. Unmatched slots are text only, never interpolated. */
  vocalOnly?: number[];
  /** Unclipped word spans for original-only edges, on the shifted clock. */
  previewWords?: Record<number, WordTiming[]>;
  offset: number;
}
/** Percentages are stored independently so a record can be shared again offline. */
export interface Grade {
  pitch: number;
  timing: number;
  duration: number;
  score: number;
}
/** A saved take. Legacy entries without an early stop are full takes. */
export interface Take extends Grade {
  id: string;
  date: string;
  record: boolean;
  scoringVersion?: number | string;
  stoppedAt?: number;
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
  return history
    .filter((t) => t.id === id && t.stoppedAt === undefined)
    .sort((a, b) => b.score - a.score)[0]?.score;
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
    return hz >= 70 && hz < 1100 && clarity >= 0.75
      ? 69 + 12 * Math.log2(hz / 440)
      : 0;
  };
}
/** Ordinary amplitude-based dBFS threshold for live microphone scoring. */
export const MIC_RMS_GATE_DB = -48;

export interface PitchObservation {
  hz: number;
  clarity: number;
  rmsDb: number;
  midi: number;
  rejection?: "level" | "clarity" | "range";
}

/** Expose raw estimator output alongside the accepted scoring observation. */
export function pitchObserver(
  size: number,
  gate = MIC_RMS_GATE_DB,
  confidence = 75,
) {
  const estimator = PitchDetector.forFloat32Array(size);
  estimator.minVolumeDecibels = -42;
  return (samples: Float32Array, rate: number): PitchObservation => {
    let squares = 0;
    for (const sample of samples) squares += sample * sample;
    const rmsDb = 10 * Math.log10(squares / samples.length);
    const [hz, clarity] = estimator.findPitch(samples, rate);
    const rejection =
      rmsDb < gate
        ? "level"
        : clarity < confidence / 100
          ? "clarity"
          : hz < 70 || hz >= 1100
            ? "range"
            : undefined;
    return {
      hz,
      clarity,
      rmsDb,
      midi: rejection ? 0 : 69 + 12 * Math.log2(hz / 440),
      rejection,
    };
  };
}

/** Convert reference MIDI pitch to Hz for the live comparison. */
export function midiFrequency(midi: number) {
  return 440 * 2 ** ((midi - 69) / 12);
}

/** Report the signed octave difference and the signed error used by scoring. */
export function pitchDeviation(measured: number, reference: number) {
  const delta = measured - reference;
  return {
    raw: delta * 100,
    folded: (delta - 12 * Math.round(delta / 12)) * 100,
  };
}

/** Compare against the sound that prompted the sample, accounting for input/output delay. */
export function frame(seconds: number, latency: number) {
  return Math.floor((seconds - latency / 1000) / 0.04);
}
/** Fold differences into the nearest octave. Half a semitone receives full credit, and credit reaches zero at 1.25 semitones. */
function affinity(a: number, b: number, tolerance: number) {
  const delta = Math.abs(a - b) % 12;
  return Math.max(
    0,
    Math.min(1, (tolerance / 100 + 0.75 - Math.min(delta, 12 - delta)) / 0.75),
  );
}
/** Distinguishes comparable takes while retaining older history. */
export const SCORING_VERSION = 2;

/** One pitch observation per 40 ms of audio. Rests are excluded. Timing and
 * sustain credit require a matching pitch, so a held wrong note earns zero. */
export class PerformanceScore {
  private matches: Float32Array;
  private notes: number[];
  private rules;
  constructor(
    notes: number[],
    rules = {
      tolerance: 50,
      attack: 200,
      pitchWeight: 60,
      timingWeight: 30,
      durationWeight: 10,
    },
  ) {
    this.rules = rules;
    this.notes = notes;
    this.matches = new Float32Array(notes.length);
  }

  /** Map the measured pitch to fractional credit at this exact reference frame. */
  add(index: number, midi: number) {
    if (this.notes[index])
      this.matches[index] = midi
        ? affinity(midi, this.notes[index], this.rules.tolerance)
        : 0;
  }

  /** Recent pitch accuracy over voiced reference frames in the latest second. */
  recent(end: number) {
    let credit = 0,
      frames = 0;
    for (
      let i = Math.max(0, end - 25);
      i < Math.min(end, this.notes.length);
      i++
    ) {
      if (this.notes[i]) {
        credit += this.matches[i];
        frames++;
      }
    }
    return frames ? Math.round((100 * credit) / frames) : null;
  }

  /** Grade the elapsed prefix for the HUD or the complete reference at song end. */
  grade(end = this.notes.length): Grade {
    let credit = 0,
      frames = 0,
      attacks = 0,
      count = 0;
    const limit = Math.min(end, this.notes.length);
    for (let i = 0; i < limit;) {
      const n = this.notes[i];
      if (!n) {
        i++;
        continue;
      }
      const first = i;
      let attack = 0;
      while (i < limit && this.notes[i] === n) {
        const match = this.matches[i];
        // Use the strongest early match. One partial transient cannot lock in a bad onset.
        attack = Math.max(
          attack,
          match * Math.max(0, 1 - ((i - first) * 40) / this.rules.attack),
        );
        credit += match;
        frames++;
        i++;
      }
      attacks += attack;
      count++;
    }
    const pitch = (100 * credit) / (frames || 1);
    const timing = (100 * attacks) / (count || 1);
    // Duration measures time in tune rather than just time with any periodic input.
    // Normalize by note length first so one long hold cannot hide missed short notes.
    let sustain = 0;
    for (let i = 0; i < limit;) {
      const note = this.notes[i];
      if (!note) {
        i++;
        continue;
      }
      const first = i;
      let held = 0;
      while (i < limit && this.notes[i] === note)
        held += Number(this.matches[i++] >= 0.5);
      sustain += held / (i - first);
    }
    const duration = (100 * sustain) / (count || 1);
    const { pitchWeight: p, timingWeight: t, durationWeight: d } = this.rules;
    return {
      pitch: Math.round(pitch),
      timing: Math.round(timing),
      duration: Math.round(duration),
      score: Math.round((p * pitch + t * timing + d * duration) / (p + t + d)),
    };
  }
}
