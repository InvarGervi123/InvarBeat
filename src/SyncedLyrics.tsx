/** Render supplied text verbatim. Advance from the media clock, independently
 * of microphone scoring and latency compensation. */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Reference, WordTiming } from "./core";

type Props = {
  reference: Reference;
  media: () => HTMLAudioElement | null;
  offset?: number;
  upcoming?: boolean;
};

export function SyncedLyrics({
  reference,
  media,
  offset = 0,
  upcoming,
}: Props) {
  const [cue, setCue] = useState({ index: -1, active: false });
  const nodes = useRef(new Map<number, HTMLSpanElement>());
  const current = useRef(cue);
  const getter = useRef(media);
  getter.current = media;

  const bounds = useMemo(
    () =>
      reference.lines.map(([start, end], i) => {
        const words = reference.words?.[i];
        const first = words?.[0];
        return [
          first?.[0] === 0 ? first[1] : start,
          Math.max(end, words?.at(-1)?.[2] ?? end),
        ];
      }),
    [reference],
  );

  useEffect(() => {
    const player = getter.current();
    if (!player) return;
    let id = 0;
    const tick = () => {
      const time = player.currentTime - offset;
      let next = bounds.findIndex(([start]) => start > time);
      if (next < 0) next = bounds.length;
      const active = next > 0 && time < bounds[next - 1][1];
      const index = active ? next - 1 : next < bounds.length ? next : -1;
      const timings = active ? reference.words?.[index] : undefined;
      if (
        index !== current.current.index ||
        active !== current.current.active
      ) {
        current.current = { index, active };
        setCue(current.current);
      }
      for (const timing of timings ?? []) {
        const node = nodes.current.get(timing[0]);
        if (node?.dataset.cue === String(index))
          node.style.setProperty("--sung", progress(timing, time) + "%");
      }
    };
    const loop = () => {
      tick();
      if (!player.paused && !player.ended) id = requestAnimationFrame(loop);
    };
    const sync = () => {
      cancelAnimationFrame(id);
      loop();
    };
    const events = [
      "play",
      "pause",
      "seeking",
      "seeked",
      "timeupdate",
      "ended",
    ] as const;
    for (const event of events) player.addEventListener(event, sync);
    sync();
    return () => {
      cancelAnimationFrame(id);
      for (const event of events) player.removeEventListener(event, sync);
    };
  }, [reference, bounds, offset]);

  const text = reference.lines[cue.index]?.[2];
  const timings = reference.words?.[cue.index];
  const next = reference.lines[cue.index + Number(cue.active)]?.[2];
  let word = 0;
  return (
    <div className="lyrics">
      <h2 dir="auto">
        {cue.active && text
          ? text.split(/(\s+)/u).map((part, i) => {
              if (!part || /^\s+$/u.test(part)) return part;
              const k = word++;
              const timing = timings?.find((t) => t[0] === k);
              if (!timing) return part;
              return (
                <bdi
                  className="lyric-word"
                  dir="auto"
                  data-cue={cue.index}
                  key={cue.index + ":" + i}
                  ref={(node) => {
                    if (node) {
                      nodes.current.set(k, node);
                      node.style.setProperty(
                        "--sung",
                        progress(
                          timing,
                          (getter.current()?.currentTime ?? 0) - offset,
                        ) + "%",
                      );
                    } else nodes.current.delete(k);
                  }}
                >
                  {part}
                </bdi>
              );
            })
          : upcoming
            ? "♫"
            : ""}
      </h2>
      {upcoming && cue.index >= 0 && <p dir="auto">{next}</p>}
    </div>
  );
}

/** Optional hand-reviewed anchors map playback seconds to a fraction of a word.
 * With only word times, the sweep interpolates between the two known bounds. */
function progress(timing: WordTiming, time: number) {
  const [, start, end, anchors] = timing;
  if (time <= start) return 0;
  if (time >= end) return 100;
  let leftTime = start;
  let leftFraction = 0;
  for (const [rightTime, rightFraction] of anchors ?? []) {
    if (time <= rightTime)
      return (
        100 *
        (leftFraction +
          ((rightFraction - leftFraction) * (time - leftTime)) /
            (rightTime - leftTime))
      );
    leftTime = rightTime;
    leftFraction = rightFraction;
  }
  return (
    100 *
    (leftFraction + ((1 - leftFraction) * (time - leftTime)) / (end - leftTime))
  );
}

/** Preserve published timings on untouched cues in a player's local lyric edit. */
export function withLyricEdits(
  reference: Reference,
  lines: Reference["lines"],
): Reference {
  if (lines === reference.lines || !reference.words)
    return { ...reference, lines };
  const original = new Map(
    reference.lines.map((cue, index) => [
      JSON.stringify(cue),
      reference.words?.[index],
    ]),
  );
  const words: NonNullable<Reference["words"]> = {};
  lines.forEach((cue, index) => {
    const timing = original.get(JSON.stringify(cue));
    if (timing) words[index] = timing;
  });
  return { ...reference, lines, words };
}
