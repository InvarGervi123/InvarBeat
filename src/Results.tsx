import { site } from "./site";
/** Offline canvas renderer. No remote art or fonts can taint the export. */
import { useEffect, useRef, useState } from "react";
import { Copy, Download, Share2, RotateCcw, Link2 } from "lucide-react";
import type { Song, Take } from "./core";
import {
  decodeVocals,
  renderFullMix,
  renderVocals,
  type CapturedTake,
} from "./recording";
/** Choose UI strings independently of a song's writing direction. */
export type Translate = (english: string, hebrew: string) => string;
/** Stable deep link opens the selected song with playback still stopped. */
export function link(song: Song) {
  return location.origin + "/?song=" + song.id;
}
/** Clipboard access can be unavailable in private contexts. Offer manual copy. */
export async function copy(text: string, t: Translate) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    window.prompt(t("Copy this text", "העתיקו את הטקסט"), text);
    return false;
  }
}
/** Use exactly the same metrics for the PNG, clipboard and native share. */
export function Results({
  song,
  take,
  t,
  retry,
  capture,
}: {
  song: Song;
  take: Take;
  t: Translate;
  retry: () => void;
  capture?: CapturedTake | null;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [href, url] = useState("");
  const [png, setPng] = useState<File>(),
    [status, setStatus] = useState("");
  const [vocalsLink, setVocalsLink] = useState("");
  const [mixLink, setMixLink] = useState("");
  const [exportError, setExportError] = useState<"vocals" | "mix">();
  useEffect(() => {
    if (!capture || !song.back) return;
    const controller = new AbortController();
    const { signal } = controller;
    const links: string[] = [];
    const backing = song.back.url;
    function makeLink(file: Blob) {
      const url = URL.createObjectURL(file);
      links.push(url);
      return url;
    }
    async function prepare() {
      try {
        const voice = await decodeVocals(capture!, signal);
        signal.throwIfAborted();
        setVocalsLink(makeLink(renderVocals(voice)));
        const mix = await renderFullMix(voice, backing, signal);
        setMixLink(makeLink(mix));
      } catch {
        if (!signal.aborted) setExportError(links.length ? "mix" : "vocals");
      }
    }
    void prepare();
    return () => {
      controller.abort();
      links.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [capture, song.back]);
  const badge =
    take.stoppedAt !== undefined
      ? t("Incomplete performance", "ביצוע לא הושלם")
      : take.record
        ? t("New personal best!", "שיא אישי חדש!")
        : t("Performance", "ביצוע");
  const metrics = [
    t("Pitch", "גובה הצליל"),
    t("Timing", "תזמון"),
    t("Duration", "משך"),
  ]
    .map(
      (label, i) =>
        label + " " + [take.pitch, take.timing, take.duration][i] + "%",
    )
    .join("  •  ");
  const text = [
    site.brand,
    song.title,
    badge,
    take.score + "%",
    metrics,
    link(song),
  ].join("\n");
  useEffect(() => {
    const c = canvas.current!.getContext("2d")!;
    let live = true,
      objectURL = "";
    void document.fonts.ready.then(() => {
      if (!live) return;
      c.fillStyle = "#000000";
      c.fillRect(0, 0, 1080, 750);
      c.textAlign = "center";
      function line(value: string, size: number, y: number, color = "white") {
        c.fillStyle = color;
        c.font =
          "bold " + size + "px Outfit Variable, Heebo Variable, sans-serif";
        c.fillText(value, 540, y, 1010);
      }
      line(site.brand, 54, 82);
      line(song.title, 64, 196);
      line(take.score + "%", 180, 394, site.accent);
      line(badge, 44, 480);
      line(metrics, 39, 565);
      line("Created & Developed by Invar Gervi", 28, 697);
      // Keep a short-lived object URL instead of encoding a large data URL on each render.
      canvas.current!.toBlob((blob) => {
        if (blob && live) {
          const file = new File([blob], "InvarBeat.png", { type: "image/png" });
          objectURL = URL.createObjectURL(file);
          url(objectURL);
          setPng(file);
        }
      });
    });
    return () => {
      live = false;
      URL.revokeObjectURL(objectURL);
    };
  }, [text]);
  async function share() {
    if (navigator.share)
      try {
        await navigator.share(
          png && navigator.canShare?.({ files: [png] })
            ? { files: [png], text }
            : { text },
        );
        return;
      } catch (e) {
        if (e instanceof DOMException && e.name === "AbortError") return;
      }
    await duplicate(text);
  }
  async function duplicate(value: string) {
    if (await copy(value, t)) setStatus(t("Copied!", "הועתק!"));
  }
  return (
    <section className="result panel">
      <h1>{t("Your results", "התוצאות שלך")}</h1>
      {take.stoppedAt !== undefined && <p>{badge}</p>}
      <canvas
        ref={canvas}
        width={1080}
        height={750}
        aria-label={text}
        role="img"
      />
      <div className="actions">
        {song.ref && (
          <button className="primary" onClick={retry}>
            <RotateCcw />
            {t("Sing again", "שוב")}
          </button>
        )}
        <button onClick={share}>
          <Share2 />
          {t("Share", "שיתוף")}
        </button>
        <a
          download="InvarBeat.png"
          href={href || undefined}
          aria-disabled={!href}
        >
          <Download />
          PNG
        </a>
        <button onClick={() => duplicate(text)}>
          <Copy />
          {t("Copy text", "העתקת טקסט")}
        </button>
        <button onClick={() => duplicate(link(song))}>
          <Link2 />
          {t("Song link", "קישור לשיר")}
        </button>
      </div>
      {capture !== undefined && (
        <>
          <div className="actions">
            <a
              href={vocalsLink || undefined}
              aria-disabled={!vocalsLink}
              download={song.title + " - Vocals.wav"}
            >
              <Download />
              {t("Vocals Only", "שירה בלבד")}
            </a>
            <a
              href={mixLink || undefined}
              aria-disabled={!mixLink}
              download={song.title + " - Full Mix.wav"}
            >
              <Download />
              {t("Full Mix", "מיקס מלא")}
            </a>
          </div>
          <p role="status">
            {capture === null || exportError === "vocals"
              ? t("Recording unavailable.", "ההקלטה אינה זמינה.")
              : exportError === "mix"
                ? t(
                    "Full mix unavailable. You can still download your vocals.",
                    "המיקס המלא אינו זמין. אפשר להוריד את השירה בלבד.",
                  )
                : mixLink
                  ? ""
                  : t(
                      "Preparing audio downloads…",
                      "מכין את קובצי השמע להורדה…",
                    )}
          </p>
        </>
      )}
      <p role="status">{status}</p>
    </section>
  );
}
