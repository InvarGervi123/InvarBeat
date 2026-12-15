/** Catalog cards are silent until the listener opens a song and presses play. */
import { useEffect, useRef, useState } from "react";
import {
  Mic,
  Search,
  Download,
  X,
  Link2,
  Trophy,
  Headphones,
  Play,
  Pause,
} from "lucide-react";
import { best, type Song, type Take } from "./core";
import { clock } from "./Game";
import { copy, link, type Translate } from "./Results";

/** The album art is independent of file names and language. */
export function cover(song: Song) {
  return song.art < 9 ? "/" + song.art + ".webp" : "/mic.webp";
}
/** Localized text matching includes the original filenames, including aliases. */
export function Library({
  songs,
  t,
  history,
  open,
  compact = false,
}: {
  songs: Song[];
  t: Translate;
  history: Take[];
  open: (song: Song) => void;
  compact?: boolean;
}) {
  const [query, search] = useState(""),
    [filter, set] = useState("all");
  const matches = songs.filter(
    (s) =>
      [s.title, s.artist, s.back?.name, s.original?.name]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase().trim()) &&
      (filter === "all" || !!s.ref === (filter === "sing")),
  );
  return (
    <>
      {!compact && (
        <>
          <h1>{t("Music library", "ספריית מוזיקה")}</h1>
          <div className="tools">
            <label>
              <Search />
              <input
                type="search"
                value={query}
                placeholder={t(
                  "Search songs or artists",
                  "חיפוש שירים או אמנים",
                )}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <select
              aria-label={t("Availability", "זמינות")}
              value={filter}
              onChange={(e) => set(e.target.value)}
            >
              <option value="all">{t("All songs", "כל השירים")}</option>
              <option value="sing">{t("Karaoke", "קריוקי")}</option>
              <option value="listen">{t("Listen only", "האזנה בלבד")}</option>
            </select>
          </div>
        </>
      )}
      {!matches.length && (
        <p>{t("No songs match your search.", "לא נמצאו שירים.")}</p>
      )}
      <div className="grid">
        {matches.map((s) => {
          const pb = best(history, s.id);
          return (
            <button className="card" key={s.id} onClick={() => open(s)}>
              <span className={"cover art" + s.art}>
                <img alt="" src={cover(s)} />
                <small dir="ltr">
                  {clock((s.back || s.original)!.duration)}
                </small>
                <span className="hover">
                  <Play fill="currentColor" />
                </span>
              </span>
              <span className="track">
                <span>
                  <b dir="auto">{s.title}</b>
                  <em>{s.artist}</em>
                </span>
                <span
                  className="mic"
                  aria-label={
                    s.ref
                      ? t("Karaoke", "קריוקי")
                      : t("Listen only", "האזנה בלבד")
                  }
                >
                  {s.ref ? <Mic /> : <Headphones />}
                </span>
              </span>
              {!compact && (
                <small>
                  {s.ref
                    ? t("Karaoke", "קריוקי")
                    : t("Listen only", "האזנה בלבד")}{" "}
                  · {t("Best", "שיא")} {pb == null ? "—" : pb + "%"}
                </small>
              )}
            </button>
          );
        })}
      </div>
    </>
  );
}
/** Native dialog supplies focus trapping and Escape. Remount the audio element
 * on version change so two mixes never play simultaneously. */
export function Detail({
  song: s,
  t,
  close,
  start,
  pb,
}: {
  song: Song;
  t: Translate;
  close: () => void;
  start: () => void;
  pb?: number;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [track, select] = useState(s.original || s.back!),
    [copied, done] = useState(false);
  const player = useRef<HTMLAudioElement>(null);
  const [playing, set] = useState(false),
    [pos, time] = useState(0),
    [err, fail] = useState(false);
  useEffect(() => {
    dialog.current!.showModal();
    return () => {
      dialog.current?.close();
    };
  }, []);
  const orig = t("Original", "מקור"),
    inst = t("Instrumental", "פלייבק");
  return (
    <dialog
      ref={dialog}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="detail">
        <div className="row">
          <button aria-label={t("Close", "סגירה")} onClick={close}>
            <X />
          </button>
          <button onClick={async () => done(await copy(link(s), t))}>
            <Link2 />
            {copied ? t("Copied", "הועתק") : t("Copy link", "העתקת קישור")}
          </button>
        </div>
        <img className={"art" + s.art} src={cover(s)} alt="" />
        <h2 dir="auto">{s.title}</h2>
        <p>{s.artist}</p>
        <div className="actions">
          {[s.original, s.back].map(
            (f, i) =>
              f && (
                <button
                  key={i}
                  aria-pressed={track === f}
                  onClick={() => {
                    if (f !== track) {
                      player.current?.pause();
                      set(false);
                      select(f);
                      time(0);
                      fail(false);
                    }
                  }}
                >
                  {i ? inst : orig}
                </button>
              ),
          )}
        </div>
        <audio
          key={track.url}
          ref={player}
          preload="none"
          src={track.url}
          onTimeUpdate={(e) => time(e.currentTarget.currentTime)}
          onPlay={() => set(true)}
          onPause={() => set(false)}
        />
        <div className="player" dir="ltr">
          <button
            aria-label={playing ? t("Pause", "השהיה") : t("Play", "השמעה")}
            onClick={() =>
              playing
                ? player.current!.pause()
                : player.current!.play().catch(() => fail(true))
            }
          >
            {playing ? <Pause /> : <Play />}
          </button>
          {clock(pos)}
          <input
            type="range"
            aria-label={t("Seek", "מיקום")}
            value={pos}
            max={track.duration}
            step=".1"
            onChange={(e) => (player.current!.currentTime = +e.target.value)}
          />
          {clock(track.duration)}
          <a
            href={track.url}
            download={track.name}
            aria-label={
              t("Download", "הורדה") + " " + (track === s.back ? inst : orig)
            }
            title={
              t("Download", "הורדה") + " " + (track === s.back ? inst : orig)
            }
          >
            <Download />
          </a>
        </div>
        {err && (
          <p role="alert">{t("Could not play audio.", "לא ניתן להשמיע.")}</p>
        )}
        {s.ref ? (
          <>
            <button className="primary" onClick={start}>
              <Mic />
              {t("Start karaoke", "התחלת קריוקי")}
            </button>
            <p>
              <Trophy size={16} /> {t("Personal best", "שיא אישי")}{" "}
              {pb == null ? "—" : pb + "%"}
            </p>
            <small>
              {t(
                "Automatically transcribed lyrics may contain errors.",
                "ייתכנו טעויות בתמלול האוטומטי.",
              )}
            </small>
          </>
        ) : (
          <p>{t("Listen only", "האזנה בלבד")}</p>
        )}
      </div>
    </dialog>
  );
}
