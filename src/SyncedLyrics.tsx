/** Render the original cue text and paint each word from the media clock. */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Reference, WordTiming } from "./core";

type Props = {
  reference: Reference;
  media: () => HTMLAudioElement | null;
  estimatedLabel: string;
  offset?: number;
  upcoming?: boolean;
};

type DisplayWord = { timing: WordTiming; estimated: boolean };

/** Fill edits and older references locally without moving their existing anchors.
 * New published songs already contain acoustic estimates from the offline pipeline. */
function cueWords(reference: Reference, row: number, original: boolean) {
  const [start, end, text] = reference.lines[row];
  const count = text.match(/\S+/gu)?.length ?? 0;
  const words = new Map<number, DisplayWord>();
  for (const timing of reference.estimatedWords?.[row] ?? [])
    words.set(timing[0], { timing, estimated: true });
  for (const timing of reference.words?.[row] ?? [])
    words.set(timing[0], { timing, estimated: false });
  if (reference.vocalOnly?.includes(row)) {
    if (original)
      for (const timing of reference.previewWords?.[row] ?? [])
        words.set(timing[0], { timing, estimated: true });
    return words;
  }

  for (let first = 0; first < count; first++) {
    if (words.has(first)) continue;
    let next = first + 1;
    while (next < count && !words.has(next)) next++;
    const left = words.get(first - 1)?.timing;
    const right = words.get(next)?.timing;
    let a = left?.[2] ?? start;
    let b = right?.[1] ?? end;
    if (b - a < 0.04 && left) {
      a = left[2] - Math.min(0.18, (left[2] - left[1]) * 0.45);
      b = Math.max(b, left[2]);
    } else if (b - a < 0.04 && right) {
      a = right[1];
      b = right[1] + Math.min(0.18, (right[2] - right[1]) * 0.45);
    }
    const step = (b - a) / (next - first);
    for (let k = first; k < next; k++) {
      words.set(k, {
        timing: [k, a + step * (k - first), a + step * (k - first + 1)],
        estimated: true,
      });
    }
    first = next - 1;
  }
  return words;
}

/** Keep both cues visible during real word-span overlaps, so neither is clipped. */
export function SyncedLyrics({
  reference,
  media,
  estimatedLabel,
  offset: originalOffset,
  upcoming,
}: Props) {
  const offset = originalOffset ?? 0;
  const [visible, setVisible] = useState({ active: [] as number[], next: -1 });
  const current = useRef(visible);
  const nodes = useRef(new Map<string, HTMLElement>());
  const getter = useRef(media);
  getter.current = media;

  const rows = useMemo(
    () =>
      reference.lines.map(([start, end], row) => {
        const slots = cueWords(reference, row, originalOffset !== undefined);
        const words = Array.from(slots.values());
        const first = words.length ? Math.min(...words.map(w => w.timing[1])) : start;
        const last = words.reduce(
          (latest, { timing }) => Math.max(latest, timing[2]),
          first,
        );
        return { words, slots, start: first, end, last };
      }),
    [reference, originalOffset],
  );

  useEffect(() => {
    const player = getter.current();
    if (!player) return;
    let id = 0;
    const tick = () => {
      const time = player.currentTime - offset;
      const active: number[] = [];
      let next = -1;
      let latest = -1;
      rows.forEach((row, index) => {
        if (!row.words.length) return;
        if (row.start > time) {
          if (next < 0 || row.start < rows[next].start) next = index;
        } else {
          if (latest < 0 || row.start >= rows[latest].start) latest = index;
          if (time < row.last) active.push(index);
        }
      });
      // The legacy line end is a display hold, not a reason to cover the next cue.
      if (latest >= 0 && time < rows[latest].end && !active.includes(latest))
        active.push(latest);
      if (
        next !== current.current.next ||
        active.length !== current.current.active.length ||
        active.some((row, index) => row !== current.current.active[index])
      ) {
        current.current = { active, next };
        setVisible(current.current);
      }
      for (const row of active) {
        for (const { timing } of rows[row].words) {
          nodes.current
            .get(row + ":" + timing[0])
            ?.style.setProperty("--sung", progress(timing, time) + "%");
        }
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
  }, [rows, offset]);

  return (
    <div className="lyrics">
      {visible.active.length === 0 && <h2>{upcoming ? "♫" : ""}</h2>}
      {visible.active.map((row) => {
        if (!rows[row]) return null;
        const text = reference.lines[row][2];
        let index = 0;
        return (
          <h2 dir="auto" key={row}>
            {text.split(/(\s+)/u).map((part, i) => {
              if (!part || /^\s+$/u.test(part)) return part;
              const slot = rows[row].slots.get(index++);
              if (!slot) return <bdi key={i}>{part}</bdi>;
              const { timing, estimated } = slot;
              const key = row + ":" + timing[0];
              return (
                <span
                  className="lyric-word"
                  data-direction={
                    /^[^\p{L}]*[\p{Script=Hebrew}\p{Script=Arabic}]/u.test(part)
                      ? "rtl"
                      : "ltr"
                  }
                  data-timing={estimated ? "estimated" : "aligned"}
                  title={estimated ? estimatedLabel : undefined}
                  key={i}
                  ref={(node) => {
                    if (node) {
                      nodes.current.set(key, node);
                      node.style.setProperty(
                        "--sung",
                        progress(
                          timing,
                          (getter.current()?.currentTime ?? 0) - offset,
                        ) + "%",
                      );
                    } else nodes.current.delete(key);
                  }}
                >
                  {part}
                </span>
              );
            })}
          </h2>
        );
      })}
      {visible.active.some((row) =>
        rows[row]?.words.some(({ estimated }) => estimated),
      ) && <small className="lyric-estimate-key">{estimatedLabel}</small>}
      {upcoming && visible.next >= 0 && (
        <p dir="auto">{reference.lines[visible.next]?.[2]}</p>
      )}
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

/** Preserve anchors and estimates on untouched cues in a player's local edit. */
export function withLyricEdits(
  reference: Reference,
  lines: Reference["lines"],
): Reference {
  if (lines === reference.lines) return reference;
  const original = new Map(
    reference.lines.map((cue, index) => [JSON.stringify(cue), index]),
  );
  const words: NonNullable<Reference["words"]> = {};
  const estimatedWords: NonNullable<Reference["estimatedWords"]> = {};
  const previewWords: NonNullable<Reference["previewWords"]> = {};
  const vocalOnly: number[] = [];
  lines.forEach((cue, index) => {
    const source = original.get(JSON.stringify(cue));
    if (source === undefined) return;
    if (reference.vocalOnly?.includes(source)) vocalOnly.push(index);
    if (reference.previewWords?.[source])
      previewWords[index] = reference.previewWords[source];
    if (reference.words?.[source]) words[index] = reference.words[source];
    if (reference.estimatedWords?.[source])
      estimatedWords[index] = reference.estimatedWords[source];
  });
  return { ...reference, lines, words, estimatedWords, vocalOnly, previewWords };
}
