/** The root owns navigation and persisted state. Audio lifetimes are confined to
 * mounted pages. A deep link only opens the picker and never requests a mic. */
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  House,
  LibraryBig,
  Trophy,
  Settings as Gear,
  Sun,
  Moon,
  Globe2,
} from "lucide-react";
import "@fontsource-variable/outfit";
import "@fontsource-variable/heebo";
import "./style.css";
import {
  type Album,
  type Song,
  type Take,
  type Grade,
  read,
  save,
  best,
  SCORING_VERSION,
} from "./core";
import { Game } from "./Game";
import { Library, Detail } from "./Library";
import { Settings } from "./Settings";
import { Records } from "./Records";
import { Results, type Translate } from "./Results";
import { Updates, restoreReleaseRoute } from "./Updates";
import type { CapturedTake } from "./recording";
import release from "../public/version.json";

const credit = "Created & Developed by Invar Gervi";
type Page =
  "home" | "library" | "records" | "settings" | "about" | "game" | "results";
/** Store tiny settings independently to avoid rewriting performance history. */
function usePreference<T>(key: string, fallback: T): [T, (value: T) => void] {
  const [v, set] = useState(() => read(key, fallback));
  return [
    v,
    (value) => {
      set(value);
      save(key, value);
    },
  ];
}
/** Route changes unmount media owners. Only saved takes reach persistent storage. */
function App() {
  const [page, route] = useState<Page>("home"),
    [songs, catalog] = useState<Song[]>([]),
    [albums, setAlbums] = useState<Album[]>([]),
    [failed, fail] = useState(false),
    [catalogReady, setCatalogReady] = useState(false);
  const [selected, select] = useState<Song>(),
    [take, result] = useState<Take>();
  const [capture, setCapture] = useState<CapturedTake | null>();
  const [history, update] = useState<Take[]>(() => read("history", [])),
    [warning, warn] = useState(false);
  const [hebrew, lang] = usePreference(
    "he",
    navigator.language.startsWith("he"),
  );
  const [dark, theme] = usePreference("dark", false);
  const [latency, adjust] = usePreference("delay", 80);
  const t: Translate = (en, he) => (hebrew ? he : en);
  const language = () => lang(!hebrew),
    toggle = () => theme(!dark);
  const pageScroll = useRef<HTMLDivElement>(null);
  const [modal, open] = useState(false);
  useEffect(() => {
    document.documentElement.lang = t("en", "he");
    document.documentElement.dir = t("ltr", "rtl");
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", dark ? "#000000" : "#f5f5ef");
  }, [hebrew, dark]);
  useEffect(() => {
    void fetch("/albums.json", { cache: "no-cache" })
      .then((response) => (response.ok ? response.json() : []))
      .then(setAlbums)
      .catch(() => {});
    fetch("/catalog.json", { cache: "no-cache" })
      .then((r) => r.json())
      .then((data: Song[]) => {
        catalog(data);
        setCatalogReady(true);
        const linked = data.find(
          (s) => s.id === new URLSearchParams(location.search).get("song"),
        );
        if (linked) {
          select(linked);
          open(true);
        }
      })
      .catch(() => fail(true));
  }, []);
  function go(p: Page) {
    open(false);
    route(p);
    if (p !== "results") setCapture(undefined);
    window.history.replaceState(null, "", "/");
    if (pageScroll.current) pageScroll.current.scrollTop = 0;
    window.scrollTo(0, 0);
  }
  function pick(s: Song) {
    select(s);
    open(true);
  }
  /** Compare with prior takes before inserting the newest result. */
  function finish(
    grade: Grade,
    recording: CapturedTake | null,
    stoppedAt?: number,
  ) {
    setCapture(recording);
    const id = selected!.id;
    const comparable = history.filter(
      (take) => take.scoringVersion === SCORING_VERSION,
    );
    const value = {
      ...grade,
      id,
      date: new Date().toISOString(),
      scoringVersion: SCORING_VERSION,
      stoppedAt,
      record:
        stoppedAt === undefined && grade.score > (best(comparable, id) ?? 0),
    };
    const next = [value, ...history];
    update(next);
    warn(!save("history", next));
    result(value);
    go("results");
  }
  const available = songs.filter((s) => s.ref);
  const library = () => go("library");
  const nav = [
    ["home", House, t("Home", "בית")],
    ["library", LibraryBig, t("Music Library", "ספריית מוזיקה")],
    ["records", Trophy, t("My Records", "השיאים שלי")],
  ] as const;
  const navigation = (className: string) => (
    <nav className={className} aria-label={t("Main navigation", "ניווט ראשי")}>
      {nav.map(([p, Icon, name]) => (
        <button
          key={p}
          aria-current={p === page ? "page" : undefined}
          onClick={() => go(p)}
        >
          <Icon />
          {name}
        </button>
      ))}
    </nav>
  );
  return (
    <div
      className={page === "game" ? "app-layout" : "app-layout with-navigation"}
    >
      <div className="page-scroll" ref={pageScroll}>
        {page !== "game" && (
          <header>
            <div className="wrap bar">
              <button className="brand" dir="ltr" onClick={() => go("home")}>
                <img alt="" src="/logo.svg?v=1.3.1" />
                InvarBeat
              </button>
              {navigation("desktop-nav")}
              <div className="utility">
                <button
                  aria-label={t("Switch to Hebrew", "מעבר לאנגלית")}
                  onClick={language}
                >
                  <Globe2 />
                  {t("EN", "HE")}
                </button>
                <button
                  aria-label={t("Toggle theme", "שינוי ערכת נושא")}
                  onClick={toggle}
                >
                  {dark ? <Sun /> : <Moon />}
                </button>
                <button
                  aria-label={t("Settings", "הגדרות")}
                  onClick={() => go("settings")}
                >
                  <Gear />
                </button>
              </div>
            </div>
          </header>
        )}
        <main className="wrap">
          {failed && (
            <button onClick={() => location.reload()}>
              {t("Catalog unavailable. Retry", "הספרייה לא זמינה. נסו שוב")}
            </button>
          )}
          {warning && (
            <p role="alert">
              {t(
                "Storage unavailable. Results are kept only until reload.",
                "האחסון לא זמין. התוצאות יישמרו עד לרענון.",
              )}
            </p>
          )}
          {page === "home" && (
            <>
              <section className="home-title">
                <div>
                  <h1>{t("Karaoke", "קריוקי")}</h1>
                  <p>
                    {t(
                      "Choose a track to listen or sing.",
                      "בחרו שיר להאזנה או לשירה.",
                    )}
                  </p>
                </div>
                <button className="primary" onClick={library}>
                  {t("Browse all songs", "לכל השירים")}
                </button>
              </section>
              <Library
                compact
                songs={available.slice(0, 5)}
                t={t}
                history={history}
                open={pick}
              />
            </>
          )}
          {page === "library" && (
            <Library
              albums={albums}
              songs={songs}
              t={t}
              history={history}
              open={pick}
            />
          )}
          {page === "records" && (
            <Records
              songs={songs}
              history={history}
              t={t}
              library={library}
              show={(h) => {
                select(songs.find((s) => s.id === h.id));
                result(h);
                go("results");
              }}
            />
          )}
          {page === "game" && selected && (
            <Game
              song={selected}
              t={t}
              latency={latency}
              exit={library}
              finish={finish}
            />
          )}
          {page === "results" && selected && take && (
            <Results
              t={t}
              song={selected}
              take={take}
              capture={capture}
              retry={() => go("game")}
            />
          )}
          {page === "settings" && (
            <Settings
              t={t}
              latency={latency}
              change={adjust}
              language={language}
              dark={dark}
              theme={toggle}
            />
          )}
          {page === "about" && (
            <section className="panel">
              <h1>{t("About", "אודות")} InvarBeat</h1>
              <p>{credit}</p>
              <p>{t("Music", "מוזיקה")} · Yam I Am Unfiltered</p>
              <p>
                {t(
                  "Your voice is analyzed on this device. Only scores and preferences are saved locally.",
                  "הקול מנותח במכשיר. רק ציונים והעדפות נשמרים מקומית.",
                )}
              </p>
              <p>
                {t(
                  "Pitch 60% · Timing 30% · Duration 10%",
                  "גובה הצליל 60% · תזמון 30% · משך 10%",
                )}
              </p>
              <small>
                v{release.version} · © 2026 Invar Gervi · Apache 2.0 (
                {t("software only", "תוכנה בלבד")})
              </small>
            </section>
          )}
        </main>
        {page !== "game" && (
          <footer className="wrap">
            <span>{credit}</span>
            <button onClick={() => go("about")}>{t("About", "אודות")}</button>
          </footer>
        )}
      </div>
      {page !== "game" && navigation("mobile-nav")}
      {modal && selected && (
        <Detail
          song={selected}
          album={albums.find((album) => album.id === selected.albumId)}
          pb={best(
            history.filter((take) => take.scoringVersion === SCORING_VERSION),
            selected.id,
          )}
          close={() => {
            open(false);
            window.history.replaceState(null, "", "/");
          }}
          start={() => go("game")}
          t={t}
        />
      )}
      <Updates
        busy={
          !catalogReady ||
          page === "settings" ||
          page === "game" ||
          modal ||
          page === "results"
        }
        t={t}
      />
    </div>
  );
}
// Register after rendering, only for production and without forcing a reload.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  void navigator.serviceWorker
    .register("/sw.js", { updateViaCache: "none" })
    .catch(() => {
      /* The web app also runs without service worker support. */
    });
}
restoreReleaseRoute();
createRoot(document.getElementById("root")!).render(<App />);
