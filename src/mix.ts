/** Wait for an individual media readiness event and release every listener on exit. */
function waitFor(audio: HTMLAudioElement, event: string, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const timer = window.setTimeout(fail, 8000);
    function cleanup() {
      clearTimeout(timer);
      audio.removeEventListener(event, done);
      audio.removeEventListener("error", fail);
      signal.removeEventListener("abort", fail);
    }
    function done() {
      cleanup();
      resolve();
    }
    function fail() {
      cleanup();
      reject(new Error("Mix unavailable"));
    }
    audio.addEventListener(event, done, { once: true });
    audio.addEventListener("error", fail, { once: true });
    signal.addEventListener("abort", fail, { once: true });
    if (signal.aborted || audio.error) fail();
  });
}

/** Map from the outgoing file's clock to the incoming file. Keep the outgoing
 * mix playing during loading and seeking, then hand over without overlap. */
export async function switchMix(
  from: HTMLAudioElement,
  to: HTMLAudioElement,
  offset: number,
  signal: AbortSignal,
) {
  to.preload = "auto";
  if (!to.readyState) await waitFor(to, "loadedmetadata", signal);
  const target = (time: number) =>
    Math.max(0, Math.min(time + offset, to.duration));
  const position = target(from.currentTime);
  if (Math.abs(to.currentTime - position) > 0.01) {
    to.currentTime = position;
    if (to.seeking) await waitFor(to, "seeked", signal);
  }
  if (to.readyState < 2) await waitFor(to, "loadeddata", signal);
  signal.throwIfAborted();
  const wasPlaying = !from.paused && !from.ended;
  // Re-read the outgoing position after buffering so the switch stays aligned.
  const latest = target(from.currentTime);
  if (Math.abs(to.currentTime - latest) > 0.08) to.currentTime = latest;
  to.volume = from.volume;
  to.muted = from.muted;
  if (!wasPlaying || latest >= to.duration) {
    from.pause();
    return;
  }
  from.pause();
  try {
    await to.play();
    signal.throwIfAborted();
  } catch (error) {
    to.pause();
    if (!signal.aborted) void from.play().catch(() => {});
    throw error;
  }
}
