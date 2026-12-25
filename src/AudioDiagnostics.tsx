import { site } from "./site";
import type { RefObject } from "react";
import { midiFrequency, pitchDeviation, type PitchObservation } from "./core";

export type DiagnosticFrame = {
  observation: PitchObservation;
  expected: number;
};

/** Optional local readout for the exact observation and reference frame used to score. */
export function AudioDiagnostics({
  frame,
  details,
  onToggle,
  delay,
  centerDelay,
  t,
}: {
  frame: DiagnosticFrame | null;
  details: RefObject<HTMLDetailsElement | null>;
  onToggle: () => void;
  delay: number;
  centerDelay: number;
  t: (english: string, hebrew: string) => string;
}) {
  const observation = frame?.observation;
  const expected = frame?.expected ?? 0;
  const difference =
    observation?.midi && expected
      ? pitchDeviation(observation.midi, expected)
      : null;
  const format = (value: number | undefined, unit: string) =>
    value === undefined || !Number.isFinite(value)
      ? "—"
      : value.toFixed(1) + " " + unit;
  const status =
    observation?.rejection === "level"
      ? t("Below −", "מתחת ל־‎−") + Math.abs(site.gate) + " dBFS"
      : observation?.rejection === "clarity"
        ? t("Low pitch confidence", "ודאות גובה צליל נמוכה")
        : observation?.rejection === "range"
          ? t("Outside pitch range", "מחוץ לטווח גובה הצליל")
          : frame && !expected
            ? t(
                "No reference pitch at this moment",
                "אין גובה צליל להשוואה כרגע",
              )
            : null;
  const rows = [
    [t("Mic level", "עוצמת מיקרופון"), format(observation?.rmsDb, "dBFS")],
    [t("Detected", "תדר מזוהה"), format(observation?.hz || undefined, "Hz")],
    [
      t("Expected", "תדר ייחוס"),
      format(expected ? midiFrequency(expected) : undefined, "Hz"),
    ],
    [
      t("Pitch confidence", "ודאות גובה הצליל"),
      format(observation && observation.clarity * 100, "%"),
    ],
    [t("Configured latency", "השהיה מוגדרת"), format(delay, "ms")],
    [t("Scoring offset", "היסט לניקוד"), format(delay + centerDelay, "ms")],
    [t("Raw deviation", "סטייה גולמית"), format(difference?.raw, "¢")],
    [
      t("Octave-folded deviation", "סטייה לאחר קיפול אוקטבות"),
      format(difference?.folded, "¢"),
    ],
  ];
  return (
    <details className="audio-diagnostics" ref={details} onToggle={onToggle}>
      <summary>{t("Audio diagnostics", "אבחון שמע")}</summary>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd dir="ltr">{value}</dd>
          </div>
        ))}
      </dl>
      {status && <p>{status}</p>}
      <p>
        {t(
          "Purple is the guide. White is your accepted microphone pitch. Scoring treats octaves as equivalent.",
          "סגול הוא הייחוס. לבן הוא גובה הצליל שנקלט במיקרופון. הניקוד מתייחס לאוקטבות כשקולות.",
        )}
      </p>
    </details>
  );
}
