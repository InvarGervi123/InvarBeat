/** Local cue editing uses seconds on the backing track, including when
 * previewing the original. Exported corrections use the importer schema. */
import { useEffect, useState } from "react";
import { read, save, type Reference, type Song } from "./core";
import type { Translate } from "./Results";

export function LyricsEditor({
  song,
  t,
  playhead,
  seek,
}: {
  song: Song;
  t: Translate;
  playhead: number;
  seek: (seconds: number) => void;
}) {
  const key = "lyrics." + song.id;
  const [rows, setRows] = useState<Reference["lines"]>();
  const [inactive, setInactive] = useState<string[]>([]);
  const [message, status] = useState("");
  useEffect(() => {
    let mounted = true;
    fetch(song.ref!, { cache: "no-cache" })
      .then((response) => response.json())
      .then((reference: Reference) => {
        if (mounted) {
          setRows(read(key, reference.lines));
          setInactive((reference.vocalOnly ?? []).map(i => JSON.stringify(reference.lines[i])));
        }
      })
      .catch(() => {
        if (mounted)
          status(t("Lyrics could not be loaded.", "טעינת המילים נכשלה."));
      });
    return () => {
      mounted = false;
    };
  }, [key, song.ref]);

  function update(index: number, column: number, value: number | string) {
    setRows((rows) =>
      rows?.map((row, i) =>
        i === index
          ? (row.map((entry, j) =>
              j === column ? value : entry,
            ) as typeof row)
          : row,
      ),
    );
    status("");
  }

  function commit(download: boolean) {
    const lines = rows!
      .map(([start, end, text]): Reference["lines"][number] => [
        start,
        end,
        text,
      ])
      .sort((a, b) => a[0] - b[0]);
    if (
      lines.some(
        ([start, end, text], i) =>
          !Number.isFinite(start) ||
          !Number.isFinite(end) ||
          start < 0 ||
          start > end ||
          (start === end && !inactive.includes(JSON.stringify([start, end, text]))) ||
          end > song.back!.duration ||
          !text.trim() ||
          (i > 0 && start < lines[i - 1][1]),
      )
    ) {
      status(
        t(
          "Use non-overlapping times within the track and enter text for every cue.",
          "הזינו זמנים ללא חפיפה בתוך השיר וטקסט בכל שורה.",
        ),
      );
      return;
    }
    if (download) {
      const url = URL.createObjectURL(
        new Blob([JSON.stringify({ lines }, null, 2)], {
          type: "application/json",
        }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = song.id + ".json";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } else {
      status(
        save(key, lines)
          ? t("Saved on this device.", "נשמר במכשיר.")
          : t(
              "Could not save. Export to keep your edits.",
              "השמירה נכשלה. אפשר לייצא את העריכה.",
            ),
      );
    }
  }

  return (
    <div className="cue-editor">
      {rows && (
        <>
          <p>
            {t(
              "Times use the instrumental clock, in seconds.",
              "הזמנים נמדדים מתחילת הפלייבק, בשניות.",
            )}
          </p>
          <div className="cue-list">
            {rows.map(([start, end, text], index) => (
              <fieldset key={index}>
                <legend>
                  {t("Cue", "שורה")} {index + 1}
                </legend>
                <input
                  aria-label={t("Lyrics", "מילים")}
                  dir="auto"
                  value={text}
                  onChange={(e) => update(index, 2, e.target.value)}
                />
                <label>
                  {t("Start", "התחלה")}{" "}
                  <input
                    type="number"
                    min="0"
                    step=".01"
                    value={Number.isFinite(start) ? start : ""}
                    onChange={(e) => update(index, 0, e.target.valueAsNumber)}
                  />
                </label>
                <label>
                  {t("End", "סוף")}{" "}
                  <input
                    type="number"
                    min="0"
                    step=".01"
                    value={Number.isFinite(end) ? end : ""}
                    onChange={(e) => update(index, 1, e.target.valueAsNumber)}
                  />
                </label>
                <button
                  disabled={!Number.isFinite(start)}
                  onClick={() => seek(start)}
                >
                  {t("Seek to cue", "מעבר לשורה")}
                </button>
                <button
                  onClick={() => {
                    setRows(rows.filter((_, i) => i !== index));
                    status("");
                  }}
                >
                  {t("Remove", "הסרה")}
                </button>
              </fieldset>
            ))}
          </div>
          <div className="actions">
            <button
              onClick={() => {
                const start = Math.min(
                  playhead,
                  Math.max(0, song.back!.duration - 0.01),
                );
                setRows([
                  ...rows,
                  [start, Math.min(start + 2, song.back!.duration), ""],
                ]);
                status("");
              }}
            >
              {t("Add at playhead", "הוספה במיקום הנוכחי")}
            </button>
            <button className="primary" onClick={() => commit(false)}>
              {t("Save on device", "שמירה במכשיר")}
            </button>
            <button onClick={() => commit(true)}>
              {t("Export corrections", "ייצוא תיקונים")}
            </button>
          </div>
        </>
      )}
      <p role="status">{message}</p>
    </div>
  );
}
