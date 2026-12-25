import { site } from "./site";
/** Capture lives only for one take or calibration. There is no network sink. */
import { pitchObserver } from "./core";
import { TakeRecorder } from "./recording";
/** Allocate on a user gesture and release streams even if permission arrives after exit. */
export class Input {
  context = new AudioContext();
  private stream?: MediaStream;
  private analyser = this.context.createAnalyser();
  private samples = new Float32Array(2048);
  private find = pitchObserver(2048, site.gate, site.clarity);
  /** Speech filters can obscure sustained vowels. */
  async open() {
    await this.context.resume();
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: false,
        noiseSuppression: false,
        autoGainControl: false,
      },
    });
    this.stream = stream;
    if (this.context.state === "closed") {
      this.close();
      throw Error();
    }
    this.analyser.fftSize = this.samples.length;
    this.context.createMediaStreamSource(stream).connect(this.analyser);
    return stream.getAudioTracks()[0];
  }
  /** Record the existing microphone stream without monitoring it on speakers. */
  record(delayMs: number) {
    return new TakeRecorder(this.stream!, delayMs / 1000);
  }

  /** Pitch describes the middle of the analyser window, before its newest sample. */
  get windowCenterDelay() {
    return (500 * this.samples.length) / this.context.sampleRate;
  }

  /** Reuse the same buffer every frame to avoid garbage collection pauses. */
  pitch() {
    this.analyser.getFloatTimeDomainData(this.samples);
    return this.find(this.samples, this.context.sampleRate);
  }
  /** Measure speaker-to-mic delay with three short pulses. Reject inconsistent readings. */
  async calibrate() {
    const ctx = this.context;
    const waits: number[] = [];
    const sleep = (ms: number) =>
      new Promise((resolve) => setTimeout(resolve, ms));
    const peak = () => {
      this.analyser.getFloatTimeDomainData(this.samples);
      let top = 0;
      for (const sample of this.samples.subarray(-512))
        top = Math.max(top, Math.abs(sample));
      return top;
    };
    for (let i = 0; i < 3; i++) {
      await sleep(450);
      if (ctx.state === "closed") throw Error();
      const threshold = Math.max(0.025, peak() * 4);
      const osc = ctx.createOscillator(),
        gain = ctx.createGain();
      osc.frequency.value = 950;
      osc.connect(gain).connect(ctx.destination);
      const at = ctx.currentTime + 0.06;
      gain.gain.setValueAtTime(0.28, at);
      gain.gain.exponentialRampToValueAtTime(0.001, at + 0.09);
      osc.start(at);
      osc.stop(at + 0.1);
      const deadline = performance.now() + 650;
      while (performance.now() < deadline) {
        await sleep(5);
        const lag = ctx.currentTime - at;
        if (lag >= 0 && lag <= 0.5 && peak() > threshold) {
          waits.push(Math.round(1000 * lag));
          break;
        }
      }
    }
    if (waits.length !== 3 || Math.max(...waits) - Math.min(...waits) > 60)
      throw Error();
    return waits.sort((a, b) => a - b)[1];
  }
  /** Release the OS microphone on exit, errors and completed takes. */
  close() {
    this.stream?.getTracks().forEach((t) => t.stop());
    if (this.context.state !== "closed") void this.context.close();
  }
}
