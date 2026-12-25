import { site, settings } from "./site";
/** Self-contained take. The media element is the only playback clock. */
import { useEffect, useRef, useState } from "react";
import { Maximize, Pause, Play, RotateCcw, X, Mic } from "lucide-react";
import { SyncedLyrics, withLyricEdits } from "./SyncedLyrics";
import { AudioDiagnostics, type DiagnosticFrame } from "./AudioDiagnostics";
import { Input } from "./audio";
import type { CapturedTake, TakeRecorder } from "./recording";
import {
  PerformanceScore,
  frame,
  read,
  type Song,
  type Reference,
  type Grade,
} from "./core";

/** Format elapsed media time without rounding into the next second. */
export function clock(t: number) {
  return Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0");
}

/** Draw actual microphone pitch on a fixed scale covering the accepted vocal range. */
function chart(
  canvas: HTMLCanvasElement,
  notes: number[],
  i: number,
  history: Float32Array,
) {
  const c = canvas.getContext("2d")!;
  const w = canvas.width,
    h = canvas.height;
  c.clearRect(0, 0, w, h);
  const y = (n: number) =>
    10 + ((100 + site.padding - n) * (h - 20)) / (68 + 2 * site.padding);
  c.fillStyle = "#ffffff22";
  for (let n = 36; n <= 96; n += 4) c.fillRect(0, y(n), w, 1);
  for (let j = -40; j < 110; j++) {
    const n = notes[i + j];
    if (n) {
      c.fillStyle = j < 0 ? "#6428a0" : site.guide;
      c.fillRect((j + 40) * 8, y(n) - 5, 9, 10);
    }
  }
  c.fillStyle = "white";
  c.fillRect(320, 0, 3, h);
  c.strokeStyle = site.trace;
  c.fillStyle = site.trace;
  c.lineWidth = 2;
  c.beginPath();
  let linked = false;
  for (let j = -40; j <= 0; j++) {
    const detected = history[i + j];
    if (!detected) {
      linked = false;
      continue;
    }
    const x = (j + 40) * 8;
    if (linked) c.lineTo(x, y(detected));
    else c.moveTo(x, y(detected));
    linked = true;
  }
  c.stroke();
  if (history[i]) {
    c.beginPath();
    c.arc(320, y(history[i]), 9, 0, 2 * Math.PI);
    c.fill();
  }
}
/** Start after explicit consent. Unmount disposes both streams and outstanding frames. */
export function Game({
  song,
  latency,
  t,
  exit,
  finish,
}: {
  song: Song;
  latency: number;
  t: (en: string, he: string) => string;
  exit: () => void;
  finish: (g: Grade, capture: CapturedTake | null, stoppedAt?: number) => void;
}) {
  const audio = useRef<HTMLAudioElement>(null),
    canvas = useRef<HTMLCanvasElement>(null);
  const input = useRef<Input | null>(null),
    score = useRef<PerformanceScore | null>(null);
  const recording = useRef<TakeRecorder | null>(null);
  const finishing = useRef(false);
  const pass = useRef({ origin: 0, position: 0, end: 0, revision: 0 });
  const [practiceOpen, setPracticeOpen] = useState(false);
  const [practice, setPractice] = useState(false);
  const [section, setSection] = useState<{ a: number; b?: number }>();
  const length = song.back!.duration;
  const rules = settings(song.id);
  const diagnosticPanel = useRef<HTMLDetailsElement>(null);
  const lastObservation = useRef<DiagnosticFrame | null>(null);
  const [diagnostic, setDiagnostic] = useState<DiagnosticFrame | null>(null);
  const pitchTrace = useRef(new Float32Array(0));
  const [saving, setSaving] = useState(false);
  const [ref, setRef] = useState<Reference>(),
    [mode, set] = useState<
      "ready" | "loading" | "playing" | "paused" | "error"
    >("ready");
  const [error, msg] = useState(""),
    [time, tick] = useState(0),
    [accuracy, rate] = useState<number | null>(null),
    [cumulative, setCumulative] = useState<number | null>(null);
  function fail(message: string) {
    recording.current?.discard();
    recording.current = null;
    input.current?.close();
    audio.current?.pause();
    msg(message);
    set("error");
  }
  useEffect(() => {
    const a = audio.current!;
    return () => {
      recording.current?.discard();
      recording.current = null;
      input.current?.close();
      input.current = null;
      a.pause();
    };
  }, []);
  async function resume() {
    try {
      await input.current!.context.resume();
      await audio.current!.play();
      set("playing");
    } catch {
      set("paused");
    }
  }
  async function start() {
    finishing.current = false;
    setSaving(false);
    set("loading");
    if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext)
      return fail(
        t(
          "Microphone needs HTTPS and a supported browser.",
          "נדרש דפדפן תומך וחיבור מאובטח.",
        ),
      );
    try {
      const mic = new Input();
      input.current = mic;
      const track = await mic.open();
      track.onended = () =>
        fail(
          t(
            "Microphone disconnected. Reconnect and retry.",
            "המיקרופון נותק. חברו ונסו שוב.",
          ),
        );
      const data: Reference = await fetch(song.ref!, {
        cache: site.refCache as RequestCache,
      }).then((r) => r.json());
      if (!data.pitch?.length || !Array.isArray(data.lines)) throw Error();
      if (!audio.current || input.current !== mic) return;
      const lines = read("lyrics." + song.id, data.lines);
      setRef(withLyricEdits(data, lines));
      score.current = new PerformanceScore(data.pitch, rules);
      pitchTrace.current = new Float32Array(data.pitch.length);
      lastObservation.current = null;
      setDiagnostic(null);
      recording.current = mic.record(latency);
      audio.current.volume = rules.volume / 100;
      audio.current.src = song.back!.url;
      await resume();
    } catch (e) {
      fail(
        e instanceof DOMException && e.name === "NotAllowedError"
          ? t(
              "Allow microphone access in your browser, then retry.",
              "אשרו גישה למיקרופון בדפדפן ונסו שוב.",
            )
          : t(
              "Check the microphone and connection, then retry.",
              "בדקו את המיקרופון ואת החיבור ונסו שוב.",
            ),
      );
    }
  }
  function pause() {
    recording.current?.end(audio.current!.currentTime);
    audio.current!.pause();
    set("paused");
  }
  /** Close the old capture before moving the backing clock. Each jump begins
   * a fresh scoring pass so skipped frames and previous loops earn no credit. */
  function seek(target: number) {
    const player = audio.current;
    if (!player || !ref || finishing.current) return;
    const position = Math.min(length, Math.max(0, target));
    const origin = Math.max(0, Math.ceil(position / 0.04));
    const before =
      player.ended || !player.seeking
        ? player.currentTime
        : pass.current.position;
    recording.current?.end(before);
    pass.current = {
      origin,
      position,
      end: Math.max(before, pass.current.end),
      revision: pass.current.revision + 1,
    };
    score.current = new PerformanceScore(ref.pitch.slice(origin), rules);
    pitchTrace.current.fill(0);
    lastObservation.current = null;
    setDiagnostic(null);
    rate(null);
    setCumulative(null);
    setPractice(true);
    tick(position);
    player.currentTime = position;
    if (canvas.current)
      chart(canvas.current, ref.pitch, frame(position, 0), pitchTrace.current);
  }
  useEffect(() => {
    if (mode !== "playing" || !ref) return;
    let id = 0,
      last = -Infinity,
      nextScoreUpdate = 0;
    let revision = -1;
    let firstNote = -1;
    // Background tabs can throttle animation frames. Pause on hide and use
    // media time after resume so stalls never manufacture extra samples.
    const loop = () => {
      const a = audio.current!;
      if (!a.paused && !a.seeking && a.readyState >= 3) {
        const state = pass.current;
        state.position = a.currentTime;
        state.end = Math.max(state.end, a.currentTime);
        if (section?.b !== undefined && a.currentTime >= section.b) {
          seek(section.a);
          id = requestAnimationFrame(loop);
          return;
        }
        if (revision !== state.revision) {
          revision = state.revision;
          firstNote = ref.pitch.findIndex(
            (pitch, index) => index >= state.origin && Boolean(pitch),
          );
          last = -Infinity;
          nextScoreUpdate = 0;
        }
        const displayFrame = frame(a.currentTime, 0);
        chart(canvas.current!, ref.pitch, displayFrame, pitchTrace.current);
        tick(a.currentTime);
        const i = frame(
          a.currentTime,
          latency + input.current!.windowCenterDelay,
        );
        // Ignore analyser samples that still straddle a seek discontinuity.
        if (
          i !== last &&
          i >= state.origin &&
          (state.revision === 0 ||
            a.currentTime >=
              state.origin * 0.04 +
                (latency + input.current!.windowCenterDelay * 2) / 1000)
        ) {
          if (i < last) {
            nextScoreUpdate = 0;
            pitchTrace.current.fill(0);
          }
          last = i;
          const observation = input.current!.pitch();
          const expected = ref.pitch[i] ?? 0;
          const n = observation.midi;
          lastObservation.current = { observation, expected };
          score.current!.add(i - state.origin, n);
          if (i >= 0 && i < pitchTrace.current.length) {
            pitchTrace.current[i] = n;
          }
          if (a.currentTime >= nextScoreUpdate) {
            nextScoreUpdate = a.currentTime + 0.16;
            rate(score.current!.recent(i + 1 - state.origin));
            if (diagnosticPanel.current?.open)
              setDiagnostic(lastObservation.current);
            const elapsed = i + 1 - state.origin;
            setCumulative(
              firstNote >= 0 && i >= firstNote
                ? score.current!.grade(elapsed).score
                : null,
            );
          }
        }
      }
      id = requestAnimationFrame(loop);
    };
    const hide = () => {
      if (document.hidden) pause();
    };
    document.addEventListener("visibilitychange", hide);
    loop();
    return () => {
      cancelAnimationFrame(id);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [mode, ref, latency, section]);
  async function complete(early: boolean) {
    const media = audio.current;
    if (!media || finishing.current || !score.current) return;
    const duration = media.currentTime;
    if (early && duration <= 0) return;
    const partial = practice || (early && !media.ended);
    finishing.current = true;
    setSaving(true);
    const recorder = recording.current;
    const mic = input.current;
    if (!media.ended) pause();
    // Use the same compensated boundary as live scoring. Reference notes
    // beyond this prefix never enter the denominator for an early save.
    const stopFrame =
      frame(duration, latency + (mic?.windowCenterDelay ?? 0)) + 1;
    const grade = score.current.grade(
      partial ? Math.max(0, stopFrame - pass.current.origin) : undefined,
    );
    const capture = await recorder?.complete(
      duration,
      Math.max(duration, pass.current.end),
    );
    if (
      audio.current === media &&
      input.current === mic &&
      recording.current === recorder
    )
      finish(grade, capture ?? null, partial ? duration : undefined);
  }
  const vocalStart = ref?.pitch.findIndex(Boolean) ?? -1;
  const intro = Math.max(
    0,
    Math.min(
      vocalStart >= 0 ? vocalStart * 0.04 : Infinity,
      ref?.lines[0]?.[0] ?? Infinity,
    ) - 0.35,
  );
  const active = mode === "playing" || mode === "paused";
  return (
    <section className="game panel">
      <audio
        ref={audio}
        onPlaying={(e) => {
          if (!e.currentTarget.seeking && !finishing.current)
            recording.current?.start(e.currentTarget.currentTime);
        }}
        onSeeked={(e) => {
          const player = e.currentTarget;
          if (!player.paused && player.readyState >= 3 && !finishing.current)
            recording.current?.start(player.currentTime);
        }}
        onWaiting={(e) => recording.current?.end(e.currentTarget.currentTime)}
        onPause={(e) => {
          if (!e.currentTarget.ended && e.currentTarget.paused)
            recording.current?.end(e.currentTarget.currentTime);
          if (mode === "playing" && !e.currentTarget.ended) set("paused");
        }}
        onEnded={() => {
          if (section?.b !== undefined && !finishing.current) {
            seek(section.a);
            void resume();
          } else void complete(false);
        }}
        onError={() =>
          fail(t("Playback failed. Retry.", "ההשמעה נכשלה. נסו שוב."))
        }
      />
      <div className="row">
        <button onClick={exit}>
          <X />
          {t("Exit", "יציאה")}
        </button>
        <strong dir="auto">{song.title}</strong>
        {document.fullscreenEnabled ? (
          <button
            aria-label={t("Fullscreen", "מסך מלא")}
            onClick={() =>
              document.fullscreenElement
                ? document.exitFullscreen()
                : document.querySelector(".game")?.requestFullscreen()
            }
          >
            <Maximize />
          </button>
        ) : (
          <span />
        )}
      </div>
      {!active ? (
        <>
          <Mic size={64} />
          <h2>{mode === "error" ? error : t("Mic check", "בדיקת מיקרופון")}</h2>
          <p>
            {t(
              "Use headphones. Your voice stays on this device.",
              "מומלץ להשתמש באוזניות. הקול נשאר במכשיר הזה.",
            )}
          </p>
          <button
            className="primary"
            disabled={mode === "loading"}
            onClick={start}
          >
            {mode === "loading"
              ? t("Connecting…", "מתחבר…")
              : t("Enable mic & sing", "הפעלת מיקרופון ושירה")}
          </button>
        </>
      ) : (
        <>
          <dl className="score-strip">
            <div>
              <dt>{t("Recent pitch", "דיוק בצלילים האחרונים")}</dt>
              <dd>{accuracy === null ? "—" : accuracy + "%"}</dd>
            </div>
            <div>
              <dt>
                {practice
                  ? t("Current pass", "ציון למקטע הנוכחי")
                  : t("Score so far", "ציון מצטבר")}
              </dt>
              <dd>{cumulative === null ? "—" : cumulative + "%"}</dd>
            </div>
          </dl>
          <canvas
            width={1200}
            height={340}
            ref={canvas}
            aria-label={t(
              "Reference melody and live player pitch",
              "מנגינת הייחוס וגובה הצליל בזמן אמת",
            )}
          />
          {ref && (
            <SyncedLyrics
              reference={ref}
              estimatedLabel={t(
                "Dashed underline: estimated timing",
                "קו תחתי מקווקו: תזמון משוער",
              )}
              media={() => audio.current}
              upcoming
            />
          )}
          <AudioDiagnostics
            frame={diagnostic}
            details={diagnosticPanel}
            onToggle={() => {
              if (diagnosticPanel.current?.open)
                setDiagnostic(lastObservation.current);
            }}
            delay={latency}
            centerDelay={input.current?.windowCenterDelay ?? 0}
            t={t}
          />
          <div className="karaoke-timeline" dir="ltr">
            <input
              type="range"
              min={0}
              max={length}
              step="any"
              value={time}
              disabled={saving}
              aria-label={t("Seek karaoke", "דילוג בזמן הקריוקי")}
              aria-valuetext={clock(time) + " / " + clock(length)}
              onChange={(event) => seek(event.currentTarget.valueAsNumber)}
              onKeyDown={(event) => {
                const steps: Record<string, number> = {
                  ArrowLeft: -5,
                  ArrowDown: -5,
                  ArrowRight: 5,
                  ArrowUp: 5,
                };
                const seconds = steps[event.key];
                if (seconds === undefined) return;
                event.preventDefault();
                seek(audio.current!.currentTime + seconds);
              }}
            />
            <span>
              {clock(time)} / {clock(length)}
            </span>
          </div>
          <div className="actions practice-controls">
            {Number.isFinite(intro) && intro > 2 && time < intro && (
              <button disabled={saving} onClick={() => seek(intro)}>
                {t("Skip intro", "דילוג על הפתיחה")}
              </button>
            )}
            <button
              className="practice-toggle"
              aria-expanded={practiceOpen}
              aria-controls="karaoke-loop-controls"
              onClick={() => setPracticeOpen(!practiceOpen)}
            >
              {t("Practice", "אימון")}
              {section?.b !== undefined && <span dir="ltr">A–B</span>}
            </button>
            <div
              id="karaoke-loop-controls"
              className="loop-controls"
              data-open={practiceOpen}
            >
              <button
                disabled={saving}
                onClick={() => setSection({ a: audio.current!.currentTime })}
              >
                {t("Set A", "קביעת A")}
              </button>
              <button
                disabled={saving || !section || time < section.a + 1}
                onClick={() => {
                  if (!section) return;
                  setSection({ a: section.a, b: audio.current!.currentTime });
                  setPractice(true);
                }}
              >
                {t("Set B", "קביעת B")}
              </button>
              {section && (
                <button disabled={saving} onClick={() => setSection(undefined)}>
                  {t("Clear loop", "ביטול לולאה")}
                </button>
              )}
              {section && (
                <span dir="ltr">
                  A {clock(section.a)}
                  {section.b !== undefined && " · B " + clock(section.b)}
                </span>
              )}
            </div>
          </div>
          {practice && (
            <p className="practice-status">
              {t(
                "Practice · saved as incomplete",
                "אימון · יישמר כביצוע שלא הושלם",
              )}
            </p>
          )}
          <div className="actions karaoke-actions">
            <button
              className="primary"
              disabled={saving}
              onClick={mode === "paused" ? resume : pause}
            >
              {mode === "paused" ? (
                <>
                  <Play />
                  {t("Resume", "המשך")}
                </>
              ) : (
                <>
                  <Pause />
                  {t("Pause", "השהיה")}
                </>
              )}
            </button>
            <button
              disabled={saving}
              onClick={() => {
                audio.current!.pause();
                recording.current?.discard();
                recording.current = input.current!.record(latency);
                pass.current = { origin: 0, position: 0, end: 0, revision: 0 };
                setPractice(false);
                setSection(undefined);
                audio.current!.currentTime = 0;
                score.current = new PerformanceScore(ref!.pitch, rules);
                pitchTrace.current.fill(0);
                lastObservation.current = null;
                setDiagnostic(null);
                tick(0);
                rate(null);
                setCumulative(null);
                void resume();
              }}
            >
              <RotateCcw />
              {t("Restart", "התחלה מחדש")}
            </button>
            <button
              disabled={saving || time <= 0}
              onClick={() => void complete(true)}
            >
              {saving
                ? t("Saving…", "שומר…")
                : t("Finish and save", "סיום ושמירה")}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
