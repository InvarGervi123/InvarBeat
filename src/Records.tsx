/** Local-only history with per-song summaries and replayable result cards. */
import { useState } from "react";
import { Trophy, ChevronRight } from "lucide-react";
import type { Song, Take } from "./core";
import type { Translate } from "./Results";
import { cover } from "./Library";
/** Derive statistics from completed takes so filtering never changes stored records. */
export function Records({
  t,
  songs,
  history,
  show,
  library,
}: {
  t: Translate;
  songs: Song[];
  history: Take[];
  show: (take: Take) => void;
  library: () => void;
}) {
  const [id, filter] = useState(""),
    [sort, order] = useState("date");
  const rows = history
    .filter((h) => !id || h.id === id)
    .sort((a, b) =>
      sort === "date" ? b.date.localeCompare(a.date) : b.score - a.score,
    );
  const scores = rows.map((r) => r.score);
  return (
    <>
      <h1>{t("Personal records", "שיאים אישיים")}</h1>
      <div className="tools">
        <select
          aria-label={t("Filter songs", "סינון שירים")}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">{t("All songs", "כל השירים")}</option>
          {songs.map((s) => (
            <option value={s.id} key={s.id}>
              {s.title}
            </option>
          ))}
        </select>
        <select
          aria-label={t("Sort", "מיון")}
          onChange={(e) => order(e.target.value)}
        >
          <option value="date">{t("Newest first", "מהחדש לישן")}</option>
          <option value="score">
            {t("Highest score", "הציון הגבוה ביותר")}
          </option>
        </select>
      </div>
      <div className="stats">
        {[
          t("Performances", "ביצועים"),
          t("Best score", "שיא"),
          t("Average", "ממוצע"),
        ].map((a, i) => (
          <div className="panel" key={a}>
            {a}
            <h2>
              {i === 0
                ? rows.length
                : rows.length
                  ? (i === 1
                      ? Math.max(...scores)
                      : Math.round(
                          scores.reduce((a, b) => a + b, 0) / rows.length,
                        )) + "%"
                  : "—"}
            </h2>
          </div>
        ))}
      </div>
      {!rows.length && (
        <section className="panel empty">
          <Trophy size={38} />
          <h2>{t("No performances yet", "עדיין אין ביצועים")}</h2>
          <button className="primary" onClick={library}>
            {t("Choose a song", "בחירת שיר")}
          </button>
        </section>
      )}
      {rows.map((h) => {
        const song = songs.find((s) => s.id === h.id);
        return (
          <button
            className="entry"
            key={h.date}
            disabled={!song}
            onClick={() => show(h)}
          >
            {song && <img alt="" src={cover(song)} />}
            <span>
              <b dir="auto">{song?.title || h.id}</b>
              <em>{new Date(h.date).toLocaleString(t("en", "he"))}</em>
            </span>
            {h.record && <Trophy />}
            {h.score}%<ChevronRight />
          </button>
        );
      })}
    </>
  );
}
