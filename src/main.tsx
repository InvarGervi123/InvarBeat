/** The root owns navigation and persisted state. Audio lifetimes are confined to
 * mounted pages. A deep link only opens the picker and never requests a mic. */
import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  House,
  LibraryBig,
  Trophy,
  Settings as Gear,
  Sun,
  Moon,
  Globe2,
  Mic,
  Shuffle,
  ArrowRight,
  Zap,
  Music2,
  AudioLines,
  Headphones,
} from "lucide-react";
import "@fontsource-variable/outfit";
import "@fontsource-variable/heebo";
import "./style.css";
import { type Song, type Take, type Grade, read, save, best } from "./core";
import { Game } from "./Game";
import { Library, Detail } from "./Library";
import { Settings } from "./Settings";
import { Records } from "./Records";
import { Results, type Translate } from "./Results";
import { Updates } from "./Updates";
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
/** Route changes unmount media owners. Only completed takes reach persistent storage. */
function App() {
  const [page, route] = useState<Page>("home"),
    [songs, catalog] = useState<Song[]>([]),
    [failed, fail] = useState(false);
  const [selected, select] = useState<Song>(),
    [take, result] = useState<Take>();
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
  const [modal, open] = useState(false);
  useEffect(() => {
    document.documentElement.lang = t("en", "he");
    document.documentElement.dir = t("ltr", "rtl");
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [hebrew, dark]);
  useEffect(() => {
    fetch("/catalog.json", { cache: "no-cache" })
      .then((r) => r.json())
      .then((data: Song[]) => {
        catalog(data);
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
    window.history.replaceState(null, "", "/");
    window.scrollTo(0, 0);
  }
  function pick(s: Song) {
    select(s);
    open(true);
  }
  /** Compare with prior takes before inserting the newest result. */
  function finish(grade: Grade) {
    const id = selected!.id;
    const value = {
      ...grade,
      id,
      date: new Date().toISOString(),
      record: grade.score > (best(history, id) ?? 0),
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
  return (
    <>
      {page !== "game" && (
        <header>
          <div className="wrap bar">
            <button className="brand" dir="ltr" onClick={() => go("home")}>
              <img alt="" src="/logo.svg" />
              InvarBeat
            </button>
            <nav>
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
            <section className="hero">
              <div className="copy">
                <div className="eyebrow">
                  <AudioLines />
                  {t("KARAOKE STUDIO", "אולפן קריוקי")}
                </div>
                <h1>
                  {t("Ready to sing", "מוכנים לשיר")}
                  <span>?</span>
                </h1>
                <p>
                  {t(
                    "Pick a song, grab your mic and beat your best.",
                    "בחרו שיר, קחו מיקרופון ושברו את השיא שלכם.",
                  )}
                </p>
                <div className="actions">
                  <button className="yellow" onClick={library}>
                    <Mic />
                    {t("Start singing", "התחילו לשיר")}
                  </button>
                  <button
                    className="outline"
                    disabled={!available.length}
                    onClick={() =>
                      pick(
                        available[Math.floor(Math.random() * available.length)],
                      )
                    }
                  >
                    <Shuffle />
                    {t("Surprise me", "הפתיעו אותי")}
                  </button>
                </div>
              </div>
              <img className="heroArt" src="/mic.webp" alt="" />
            </section>
            <div className="heading">
              <h2>
                <Zap fill="currentColor" />
                {t("Quick picks", "בחירה מהירה")}
              </h2>
              <button onClick={library}>
                {t("View all songs", "לכל השירים")}
                <ArrowRight />
              </button>
            </div>
            <Library
              compact
              songs={available.slice(0, 5)}
              t={t}
              history={history}
              open={pick}
            />
            <div className="heading">
              <h2>
                <Music2 />
                {t("How to play", "איך משחקים")}
              </h2>
            </div>
            <div className="tips">
              {(
                [
                  [
                    Headphones,
                    t("Pick a song", "בחרו שיר"),
                    t(
                      "Preview the vocals or backing track.",
                      "האזינו למקור או לפלייבק.",
                    ),
                  ],
                  [
                    Mic,
                    t("Sing along", "שירו יחד"),
                    t(
                      "Match your voice to the yellow notes.",
                      "התאימו את הקול לתווים הצהובים.",
                    ),
                  ],
                  [
                    Trophy,
                    t("Beat your best", "שברו שיא"),
                    t(
                      "Track your scores and share a result.",
                      "עקבו אחר הציונים ושתפו תוצאה.",
                    ),
                  ],
                ] as const
              ).map(([Icon, title, desc]) => (
                <div key={title}>
                  <Icon />
                  <span>
                    <b>{title}</b>
                    <em>{desc}</em>
                  </span>
                </div>
              ))}
            </div>
          </>
        )}
        {page === "library" && (
          <Library songs={songs} t={t} history={history} open={pick} />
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
          <Results t={t} song={selected} take={take} retry={() => go("game")} />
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
      {modal && selected && (
        <Detail
          song={selected}
          pb={best(history, selected.id)}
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
          !songs.length ||
          page === "settings" ||
          page === "game" ||
          modal ||
          page === "results"
        }
        t={t}
      />
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
