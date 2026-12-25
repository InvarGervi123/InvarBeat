import { site, scoringVersion } from "./site";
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
import {
  best,
  read,
  type Reference,
  type Album,
  type Song,
  type Take,
} from "./core";
import { SyncedLyrics, withLyricEdits } from "./SyncedLyrics";
import { LyricsEditor } from "./LyricsEditor";
import { switchMix } from "./mix";
import { clock } from "./Game";
import { copy, link, type Translate } from "./Results";

/** Localized text matching includes the original filenames, including aliases. */
export function Library({
  songs,
  t,
  history,
  open,
  compact = false,
  albums = [],
}: {
  songs: Song[];
  t: Translate;
  history: Take[];
  open: (song: Song) => void;
  compact?: boolean;
  albums?: Album[];
}) {
  const [query, search] = useState(""),
    [filter, set] = useState("all"),
    [collection, choose] = useState("");
  const matches = songs.filter(
    (s) =>
      (!collection ||
        (collection === "-" ? !s.albumId : s.albumId === collection)) &&
      [
        s.title,
        s.artist,
        s.category,
        s.back?.name,
        s.original?.name,
        albums.find((album) => album.id === s.albumId)?.title,
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase().trim()) &&
      (filter === "all" || !!s.ref === (filter === "sing")),
  );
  const groups = compact
    ? [{ songs: matches }]
    : [
        ...albums.map((album) => ({
          album,
          songs: matches.filter((song) => song.albumId === album.id),
        })),
        {
          songs: matches.filter(
            (song) => !albums.some((album) => album.id === song.albumId),
          ),
        },
      ];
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
            {albums.length > 0 && (
              <select
                className="album-filter"
                aria-label={t("Album", "אלבום")}
                value={collection}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="">{t("All releases", "כל ההוצאות")}</option>
                {albums.map((album) => (
                  <option key={album.id} value={album.id}>
                    {album.title}
                  </option>
                ))}
                {songs.some((song) => !song.albumId) && (
                  <option value="-">{t("Singles", "סינגלים")}</option>
                )}
              </select>
            )}
          </div>
        </>
      )}
      {!matches.length && (
        <p>{t("No songs match your search.", "לא נמצאו שירים.")}</p>
      )}
      {groups.map(
        ({ album, songs: tracks }: { album?: Album; songs: Song[] }) =>
          tracks.length > 0 && (
            <section
              className={compact ? undefined : "album-group"}
              key={album?.id ?? "singles"}
            >
              {!compact && albums.length > 0 && (
                <div className="album-heading">
                  {album?.artwork && (
                    <img src={album.artwork} alt="" loading="lazy" />
                  )}
                  <div>
                    <h2 dir="auto">
                      {album?.title ?? t("Singles", "סינגלים")}
                    </h2>
                    {album?.artist && <p dir="auto">{album.artist}</p>}
                  </div>
                </div>
              )}
              <div className="song-list">
                {tracks.map((song) => {
                  const pb = best(
                    history.filter(
                      (take) => take.scoringVersion === scoringVersion(song.id),
                    ),
                    song.id,
                  );
                  return (
                    <button
                      className="card song-row"
                      key={song.id}
                      onClick={() => open(song)}
                    >
                      <span className="track-play" aria-hidden="true">
                        {song.artwork ? (
                          <img
                            width="24"
                            height="24"
                            alt=""
                            loading="lazy"
                            src={song.artwork}
                          />
                        ) : (
                          <Play />
                        )}
                      </span>
                      <span className="song-title">
                        <b dir="auto">{song.title}</b>
                        <em>
                          {song.artist}
                          {song.category && " · " + song.category}
                        </em>
                      </span>
                      {!compact && pb !== undefined && (
                        <small>
                          {t("Best", "שיא")} {pb}%
                        </small>
                      )}
                      <small dir="ltr">
                        {clock((song.back || song.original)!.duration)}
                      </small>
                      <span
                        className="song-icon"
                        aria-label={
                          song.ref
                            ? t("Karaoke", "קריוקי")
                            : t("Listen only", "האזנה בלבד")
                        }
                      >
                        {song.ref ? <Mic /> : <Headphones />}
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>
          ),
      )}
    </>
  );
}
/** Keep both media elements stable. Only the active mix is audible. */
export function Detail({
  song: s,
  album,
  t,
  close,
  start,
  pb,
}: {
  song: Song;
  album?: Album;
  t: Translate;
  close: () => void;
  start: () => void;
  pb?: number;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [track, select] = useState(s.original || s.back!),
    [copied, done] = useState(false);
  const players = useRef<(HTMLAudioElement | null)[]>([]);
  const pending = useRef<AbortController | null>(null);
  const active = useRef(track === s.back ? 1 : 0);
  const [playing, set] = useState(false),
    [pos, time] = useState(0),
    [volume, setVolume] = useState(1),
    [editing, editLyrics] = useState(false),
    [switching, setSwitching] = useState(false),
    [err, fail] = useState(false);
  const [previewLyrics, setPreviewLyrics] = useState<Reference>();
  const [loadLyrics, setLoadLyrics] = useState(false);
  useEffect(() => {
    if (!loadLyrics || previewLyrics || !s.ref) return;
    const controller = new AbortController();
    void fetch(s.ref, {
      signal: controller.signal,
      cache: site.refCache as RequestCache,
    })
      .then((response) => response.json())
      .then((reference: Reference) => {
        if (!controller.signal.aborted && Array.isArray(reference.lines)) {
          const lines = read("lyrics." + s.id, reference.lines);
          setPreviewLyrics(withLyricEdits(reference, lines));
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoadLyrics(false);
      });
    return () => controller.abort();
  }, [loadLyrics, previewLyrics, s.id, s.ref]);
  useEffect(() => {
    const element = dialog.current!;
    const media = [...players.current];
    element.showModal();
    return () => {
      pending.current?.abort();
      media.forEach((player) => player?.pause());
      element.close();
    };
  }, []);
  async function choose(next: number, file: NonNullable<Song["original"]>) {
    if (next === active.current || pending.current) return;
    const previous = active.current;
    const from = players.current[previous]!;
    const to = players.current[next]!;
    const controller = new AbortController();
    pending.current = controller;
    setSwitching(true);
    fail(false);
    try {
      await switchMix(
        from,
        to,
        previous === 0 ? -(s.offset ?? 0) : (s.offset ?? 0),
        controller.signal,
      );
      active.current = next;
      select(file);
      time(to.currentTime);
      set(!to.paused);
    } catch {
      if (!controller.signal.aborted) fail(true);
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setSwitching(false);
    }
  }
  function togglePlayback() {
    const player = players.current[active.current]!;
    fail(false);
    if (!player.paused) player.pause();
    else {
      void player.play().catch((error) => {
        if (error?.name !== "AbortError") fail(true);
      });
      const standby = players.current[1 - active.current];
      if (standby && site.preload) standby.preload = "auto";
    }
  }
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
        <h2 dir="auto">{s.title}</h2>
        <p>{s.artist}</p>
        {album && <p dir="auto">{album.title}</p>}
        <div className="actions">
          {[s.original, s.back].map(
            (f, i) =>
              f && (
                <button
                  key={i}
                  aria-pressed={track === f}
                  disabled={switching}
                  onClick={() => void choose(i, f)}
                >
                  {i ? inst : orig}
                </button>
              ),
          )}
        </div>
        {[s.original, s.back].map(
          (file, index) =>
            file && (
              <audio
                key={file.url}
                data-active={track === file}
                ref={(element) => {
                  players.current[index] = element;
                }}
                preload="none"
                src={file.url}
                onTimeUpdate={(e) => {
                  if (active.current === index)
                    time(e.currentTarget.currentTime);
                }}
                onPlay={() => {
                  if (active.current === index) {
                    setLoadLyrics(true);
                    set(true);
                  }
                }}
                onPause={() => {
                  if (active.current === index) set(false);
                }}
              />
            ),
        )}
        <div className="player" dir="ltr">
          <button
            aria-label={playing ? t("Pause", "השהיה") : t("Play", "השמעה")}
            disabled={switching}
            onClick={togglePlayback}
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
            disabled={switching}
            onChange={(e) => {
              const position = +e.target.value;
              players.current[active.current]!.currentTime = position;
              time(position);
            }}
          />
          {clock(track.duration)}
          {site.downloads && (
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
          )}
        </div>
        <label className="volume">
          {t("Volume", "עוצמה")}
          <input
            type="range"
            min="0"
            max="1"
            step=".01"
            value={volume}
            onChange={(e) => {
              const value = +e.target.value;
              players.current.forEach((player) => {
                if (player) player.volume = value;
              });
              setVolume(value);
            }}
          />
        </label>
        {switching && <p role="status">{t("Switching mix…", "מחליף גרסה…")}</p>}
        {previewLyrics && (
          <SyncedLyrics
            key={track.url}
            reference={previewLyrics}
            estimatedLabel={t(
              "Dashed underline: estimated timing",
              "קו תחתי מקווקו: תזמון משוער",
            )}
            media={() => players.current[active.current] ?? null}
            offset={track === s.original ? (s.offset ?? 0) : undefined}
          />
        )}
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
            <button
              onClick={() => editLyrics(!editing)}
              aria-expanded={editing}
            >
              {t("Edit lyrics", "עריכת מילים")}
            </button>
            {editing && (
              <LyricsEditor
                song={s}
                t={t}
                playhead={Math.max(
                  0,
                  pos - (track === s.original ? (s.offset ?? 0) : 0),
                )}
                seek={(seconds) => {
                  if (pending.current) return;
                  const player = players.current[active.current]!;
                  player.currentTime = Math.min(
                    track.duration,
                    Math.max(
                      0,
                      seconds + (track === s.original ? (s.offset ?? 0) : 0),
                    ),
                  );
                  time(player.currentTime);
                }}
              />
            )}
          </>
        ) : (
          <p>{t("Listen only", "האזנה בלבד")}</p>
        )}
      </div>
    </dialog>
  );
}
