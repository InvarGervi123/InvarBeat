/** Acoustic calibration and persistent player preferences. */
import { useEffect, useRef, useState } from "react";
import { Mic, Sun, Moon } from "lucide-react";
import { Input } from "./audio";
import type { Translate } from "./Results";

/** Keep a manual slider for headsets and noisy rooms where pulses cannot be detected. */
export function Settings({
  t,
  dark,
  theme,
  language,
  latency,
  change,
}: {
  t: Translate;
  dark: boolean;
  theme: () => void;
  language: () => void;
  latency: number;
  change: (n: number) => void;
}) {
  const mic = useRef<Input | null>(null);
  const [status, show] = useState(""),
    [busy, set] = useState(false);
  useEffect(
    () => () => {
      mic.current?.close();
      mic.current = null;
    },
    [],
  );
  async function calibrate() {
    set(true);
    show(t("Listening for three tones…", "ממתין לשלושה צלילים…"));
    try {
      const input = new Input();
      mic.current = input;
      await input.open();
      const lag = await input.calibrate();
      if (mic.current) {
        change(lag);
        show(t("Calibration saved", "הכיול נשמר"));
      }
    } catch {
      show(
        t(
          "Check microphone permission and speakers, or adjust manually.",
          "בדקו הרשאות ורמקולים או כוונו ידנית.",
        ),
      );
    } finally {
      mic.current?.close();
      set(false);
    }
  }
  return (
    <section className="panel">
      <h1>{t("Settings", "הגדרות")}</h1>
      <div className="row">
        {t("Language", "שפה")}
        <button onClick={language}>{t("עברית", "English")}</button>
      </div>
      <div className="row">
        {t("Theme", "ערכת נושא")}
        <button onClick={theme}>
          {dark ? <Sun /> : <Moon />}
          {dark ? t("Light", "בהירה") : t("Dark", "כהה")}
        </button>
      </div>
      <h2>{t("Microphone latency", "השהיית המיקרופון")}</h2>
      <p>
        {t(
          "Turn on your speakers at moderate volume and keep the room quiet. For headphones, adjust the delay manually.",
          "הפעילו רמקולים בעוצמה בינונית ושמרו על שקט. באוזניות כוונו ידנית.",
        )}
      </p>
      <label>
        {latency} ms{" "}
        <input
          dir="ltr"
          type="range"
          min={0}
          max={500}
          value={latency}
          onChange={(e) => change(+e.target.value)}
        />
      </label>
      <button className="primary" disabled={busy} onClick={calibrate}>
        <Mic />
        {t("Calibrate", "כיול")}
      </button>
      <p role="status">{status}</p>
    </section>
  );
}
