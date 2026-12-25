import { site } from "./site";
/** One compressed microphone segment, placed on the instrumental timeline. */
interface VocalSegment {
  start: number;
  end: number;
  audio: Blob;
}

/** Kept in memory for the current results screen only. */
export interface CapturedTake {
  duration: number;
  delay: number;
  segments: VocalSegment[];
}

/** Use independently decodable segments for uninterrupted playback intervals.
 * Pauses and buffering never extend the exported song timeline. */
export class TakeRecorder {
  private active?: { start: number; stop: () => void; audio: Promise<Blob> };
  private pending: Promise<VocalSegment>[] = [];
  private stops = new Set<() => void>();
  private failed = false;

  constructor(
    private stream: MediaStream,
    private delay: number,
  ) {}

  /** Start with the browser's own audio codec for cross-browser decoding. */
  start(position: number) {
    if (this.active || this.failed || typeof MediaRecorder === "undefined")
      return;
    try {
      const recorder = new MediaRecorder(this.stream, {
        audioBitsPerSecond: site.bitrate * 1000,
      });
      const chunks: Blob[] = [];
      const audio = new Promise<Blob>((resolve) => {
        recorder.ondataavailable = ({ data }) => {
          if (data.size) chunks.push(data);
        };
        recorder.onerror = () => {
          this.failed = true;
          resolve(new Blob());
        };
        recorder.onstop = () =>
          resolve(
            new Blob(chunks, { type: recorder.mimeType || chunks[0]?.type }),
          );
      });
      recorder.start();
      this.active = {
        start: position,
        audio,
        stop: () => {
          if (recorder.state !== "inactive") recorder.stop();
        },
      };
    } catch {
      this.failed = true;
    }
  }

  /** Keep capturing the brief latency tail so it can be mapped back to this
   * interval. Any audio after the corrected boundary is trimmed during export. */
  end(position: number) {
    const segment = this.active;
    if (!segment) return;
    this.active = undefined;
    const stop = () => {
      clearTimeout(timer);
      this.stops.delete(stop);
      segment.stop();
    };
    const timer = window.setTimeout(stop, this.delay * 1000);
    this.stops.add(stop);
    this.pending.push(
      segment.audio.then((audio) => ({
        start: segment.start,
        end: position,
        audio,
      })),
    );
  }

  /** Wait for the final encoded chunk before the caller releases the mic. */
  async complete(
    position: number,
    duration = position,
  ): Promise<CapturedTake | undefined> {
    this.end(position);
    const segments = (await Promise.all(this.pending)).filter(
      (segment) => segment.end > segment.start && segment.audio.size > 0,
    );
    if (this.failed || !segments.length) return;
    return { duration, delay: this.delay, segments };
  }

  /** Drop unfinished audio on restart, exit or microphone error. */
  discard() {
    this.active?.stop();
    this.active = undefined;
    this.stops.forEach((stop) => stop());
    this.pending = [];
    this.failed = true;
  }
}

const sampleRate = 48000;

/** Convert the segment's media times to sample ranges. The calibrated delay
 * applies to raw capture, with no pitch analyser window correction. */
export function segmentRange(
  start: number,
  end: number,
  delay: number,
  rate: number,
) {
  const first = Math.round(start * rate);
  return {
    first,
    last: Math.round(end * rate),
    source: Math.round(delay * rate),
  };
}

/** Encode mono voice or voice centered in the instrumental's existing stereo.
 * Both tracks keep fixed relative gains. A single peak-based attenuation pass
 * preserves their dynamics and leaves headroom before PCM quantization. */
export function encodeWave(
  voice: Float32Array,
  rate: number,
  backing?: readonly Float32Array[],
) {
  const channels = backing?.length ?? 1;
  const bytes = new ArrayBuffer(44 + voice.length * channels * 2);
  const view = new DataView(bytes);
  const label = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++)
      view.setUint8(offset + i, text.charCodeAt(i));
  };
  label(0, "RIFF");
  view.setUint32(4, bytes.byteLength - 8, true);
  label(8, "WAVE");
  label(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, channels, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * channels * 2, true);
  view.setUint16(32, channels * 2, true);
  view.setUint16(34, 16, true);
  label(36, "data");
  view.setUint32(40, bytes.byteLength - 44, true);

  const sample = (i: number, channel: number) =>
    backing
      ? Math.SQRT1_2 *
        ((voice[i] * site.mixVoice) / 100 + (backing[channel][i] ?? 0))
      : voice[i];
  let peak = 0.98;
  for (let i = 0; i < voice.length; i++)
    for (let channel = 0; channel < channels; channel++)
      peak = Math.max(peak, Math.abs(sample(i, channel)));
  const gain = 0.98 / peak;
  let offset = 44;
  for (let i = 0; i < voice.length; i++)
    for (let channel = 0; channel < channels; channel++) {
      view.setInt16(
        offset,
        Math.round(32767 * sample(i, channel) * gain),
        true,
      );
      offset += 2;
    }
  return new Blob([bytes], { type: "audio/wav" });
}

/** Resample decoded mic segments to a common clock and assemble a mono track
 * whose sample zero matches sample zero of the instrumental. */
export async function decodeVocals(take: CapturedTake, signal: AbortSignal) {
  const context = new OfflineAudioContext(1, 1, sampleRate);
  const voice = new Float32Array(Math.round(take.duration * sampleRate));
  for (const segment of take.segments) {
    signal.throwIfAborted();
    const audio = await context.decodeAudioData(
      await segment.audio.arrayBuffer(),
    );
    const { first, last, source } = segmentRange(
      segment.start,
      segment.end,
      take.delay,
      sampleRate,
    );
    const count = Math.min(
      last - first,
      voice.length - first,
      audio.length - source,
    );
    // On a repeated passage the latest captured samples replace older ones.
    // Gaps remain silent and sample positions still match the backing track.
    if (count <= 0) continue;
    voice.fill(0, first, first + count);
    for (let channel = 0; channel < audio.numberOfChannels; channel++) {
      const samples = audio.getChannelData(channel);
      for (let i = 0; i < count; i++)
        voice[first + i] += samples[source + i] / audio.numberOfChannels;
    }
  }
  return voice;
}

/** Fetch only the public backing file. Recorded audio stays in browser memory. */
export async function renderFullMix(
  voice: Float32Array,
  url: string,
  signal: AbortSignal,
) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error("Instrumental unavailable");
  const context = new OfflineAudioContext(1, 1, sampleRate);
  const backing = await context.decodeAudioData(await response.arrayBuffer());
  signal.throwIfAborted();
  const channels = Array.from(
    { length: Math.min(2, backing.numberOfChannels) },
    (_, index) => backing.getChannelData(index),
  );
  return encodeWave(voice, sampleRate, channels);
}

/** Render the aligned microphone-only PCM WAV at the export sample rate. */
export function renderVocals(voice: Float32Array) {
  return encodeWave(voice, sampleRate);
}
