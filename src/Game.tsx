/** Self-contained take. The media element is the only playback clock. */
import { useEffect, useRef, useState } from "react";
import { Maximize, Pause, Play, RotateCcw, X, Mic } from "lucide-react";
import { Input } from "./audio";
import {
  PerformanceScore,
  frame,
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
  midi: number,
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
      c.fillStyle = j < 0 ? "#a493ec" : "#f9ff65";
      c.fillRect((j + 40) * 8, y(n) - 5, 9, 10);
    }
  }
  c.fillStyle = "white";
  c.fillRect(320, 0, 3, h);
  if (midi) {
    const note = notes[i] || 60;
    c.fillStyle = "#53ffdf";
    c.beginPath();
    c.arc(
      320,
      y(midi + 12 * Math.round((note - midi) / 12)),
      12,
      0,
      2 * Math.PI,
    );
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
  finish: (g: Grade) => void;
}) {
  const audio = useRef<HTMLAudioElement>(null),
    canvas = useRef<HTMLCanvasElement>(null);
  const input = useRef<Input | null>(null),
    score = useRef<PerformanceScore | null>(null);
  const [ref, setRef] = useState<Reference>(),
    [mode, set] = useState<
      "ready" | "loading" | "playing" | "paused" | "error"
    >("ready");
  const [error, msg] = useState(""),
    [time, tick] = useState(0),
    [accuracy, rate] = useState(0);
  function fail(message: string) {
    input.current?.close();
    audio.current?.pause();
    msg(message);
    set("error");
  }
  useEffect(() => {
    const a = audio.current!;
    return () => {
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
      setRef(data);
      score.current = new PerformanceScore(data.pitch);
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
    audio.current!.pause();
    set("paused");
  }
  useEffect(() => {
    if (mode !== "playing" || !ref) return;
    let id = 0,
      last = -1;
    // Background tabs can throttle animation frames. Pause on hide and use
    // media time after resume so stalls never manufacture extra samples.
    const loop = () => {
      const a = audio.current!;
      if (!a.paused && a.readyState >= 3) {
        const i = frame(a.currentTime, latency);
        if (i !== last) {
          last = i;
          const n = input.current!.pitch();
          score.current!.add(i, n);
          chart(canvas.current!, ref.pitch, i, n);
          tick(a.currentTime);
          rate(score.current!.grade(i + 1).score);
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
  const line = ref?.lines.findIndex((l) => l[1] > time) ?? -1;
  const current = ref?.lines[line];
  const active = mode === "playing" || mode === "paused";
  return (
    <section className="game panel">
      <audio
        ref={audio}
        onPause={(e) => {
          if (mode === "playing" && !e.currentTarget.ended) set("paused");
        }}
        onEnded={() => finish(score.current!.grade())}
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
            className="yellow"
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
          <p>
            {t("Live accuracy", "דיוק בזמן אמת")} · {accuracy}%
          </p>
          <canvas
            width={1200}
            height={340}
            ref={canvas}
            aria-label={t(
              "Yellow melody and mint player pitch",
              "מנגינה בצהוב וגובה הקול בירוק",
            )}
          />
          <div className="lyrics">
            <h2 dir="auto">
              {mode === "paused"
                ? t("Paused", "מושהה")
                : current && current[0] <= time
                  ? current[2]
                  : "♫"}
            </h2>
            <p dir="auto">
              {current && ref?.lines[line + Number(current[0] <= time)]?.[2]}
            </p>
          </div>
          <progress dir="ltr" value={time} max={song.back!.duration} />
          <p dir="ltr">
            {clock(time)} / {clock(song.back!.duration)}
          </p>
          <div className="actions">
            <button
              className="yellow"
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
              onClick={() => {
                audio.current!.currentTime = 0;
                score.current = new PerformanceScore(ref!.pitch);
                tick(0);
                rate(0);
                void resume();
              }}
            >
              <RotateCcw />
              {t("Restart", "התחלה מחדש")}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
