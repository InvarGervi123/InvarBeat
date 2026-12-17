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

/** Draw only the six-second visible window. The measured point is folded to
 * the closest octave to match scoring without altering the measured pitch. */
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
  const y = (n: number) => h / 2 - (n - 60) * 6;
  c.fillStyle = "#ffffff22";
  for (let n = 36; n <= 84; n += 4) c.fillRect(0, y(n), w, 1);
  for (let j = -40; j < 110; j++) {
    const n = notes[i + j];
    if (n) {
      c.fillStyle = j < 0 ? "#6428a0" : "#a855f7";
      c.fillRect((j + 40) * 8, y(n) - 5, 9, 10);
    }
  }
  c.fillStyle = "white";
  c.fillRect(320, 0, 3, h);
  c.strokeStyle = "#fff";
  c.fillStyle = "#fff";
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
        cache: "no-cache",
      }).then((r) => r.json());
      if (!data.pitch?.length || !Array.isArray(data.lines)) throw Error();
      if (!audio.current || input.current !== mic) return;
      const lines = read("lyrics." + song.id, data.lines);
      setRef(withLyricEdits(data, lines));
      score.current = new PerformanceScore(data.pitch);
      pitchTrace.current = new Float32Array(data.pitch.length);
      lastObservation.current = null;
      setDiagnostic(null);
      recording.current = mic.record(latency);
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
  useEffect(() => {
    if (mode !== "playing" || !ref) return;
    let id = 0,
      last = -Infinity,
      nextScoreUpdate = 0;
    const firstNote = ref.pitch.findIndex(Boolean);
    // Background tabs can throttle animation frames. Pause on hide and use
    // media time after resume so stalls never manufacture extra samples.
    const loop = () => {
      const a = audio.current!;
      if (!a.paused && a.readyState >= 3) {
        const i = frame(
          a.currentTime,
          latency + input.current!.windowCenterDelay,
        );
        if (i !== last) {
          if (i < last) {
            nextScoreUpdate = 0;
            pitchTrace.current.fill(0);
          }
          last = i;
          const observation = input.current!.pitch();
          const expected = ref.pitch[i] ?? 0;
          const n = observation.midi;
          lastObservation.current = { observation, expected };
          score.current!.add(i, n);
          if (i >= 0 && i < pitchTrace.current.length) {
            pitchTrace.current[i] =
              n && expected ? n + 12 * Math.round((expected - n) / 12) : n;
          }
          chart(canvas.current!, ref.pitch, i, pitchTrace.current);
          tick(a.currentTime);
          if (a.currentTime >= nextScoreUpdate) {
            nextScoreUpdate = a.currentTime + 0.16;
            rate(score.current!.recent(i + 1));
            if (diagnosticPanel.current?.open)
              setDiagnostic(lastObservation.current);
            const graded =
              i >= firstNote ? score.current!.grade(i + 1).score : null;
            setCumulative(graded);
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
  }, [mode, ref, latency]);
  async function complete(early: boolean) {
    const media = audio.current;
    if (!media || finishing.current || !score.current) return;
    const duration = media.currentTime;
    if (early && duration <= 0) return;
    const partial = early && !media.ended;
    finishing.current = true;
    setSaving(true);
    const recorder = recording.current;
    const mic = input.current;
    if (partial) pause();
    // Use the same compensated boundary as live scoring. Reference notes
    // beyond this prefix never enter the denominator for an early save.
    const stopFrame =
      frame(duration, latency + (mic?.windowCenterDelay ?? 0)) + 1;
    const grade = score.current.grade(
      partial ? Math.max(0, stopFrame) : undefined,
    );
    const capture = await recorder?.complete(duration);
    if (
      audio.current === media &&
      input.current === mic &&
      recording.current === recorder
    )
      finish(grade, capture ?? null, partial ? duration : undefined);
  }
  const active = mode === "playing" || mode === "paused";
  return (
    <section className="game panel">
      <audio
        ref={audio}
        onPlaying={(e) => recording.current?.start(e.currentTarget.currentTime)}
        onWaiting={(e) => recording.current?.end(e.currentTarget.currentTime)}
        onPause={(e) => {
          if (!e.currentTarget.ended && e.currentTarget.paused)
            recording.current?.end(e.currentTarget.currentTime);
          if (mode === "playing" && !e.currentTarget.ended) set("paused");
        }}
        onEnded={() => void complete(false)}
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
              <dt>{t("Score so far", "ציון מצטבר")}</dt>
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
          <progress dir="ltr" value={time} max={song.back!.duration} />
          <p dir="ltr">
            {clock(time)} / {clock(song.back!.duration)}
          </p>
          <div className="actions">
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
                audio.current!.currentTime = 0;
                score.current = new PerformanceScore(ref!.pitch);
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
