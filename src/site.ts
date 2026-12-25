/** Versioned public settings. The preview supplies the same document as inert JSON. */
import schema from "./site-schema.json" with { type: "json" };
import bundled from "../public/site.json" with { type: "json" };
type Settings = { [K in keyof typeof schema]: (typeof schema)[K]["default"] };
type Config = {
  version: number;
  values: Partial<Settings>;
  songs: Record<string, Partial<Settings>>;
};
const preview =
  typeof document !== "undefined" && document.getElementById("studio-config");
const config: Config = preview ? JSON.parse(preview.textContent!) : bundled;
const defaults = Object.fromEntries(
  Object.entries(schema).map(([key, field]) => [key, field.default]),
) as Settings;
export const site: Settings = { ...defaults, ...config.values };
/** Resolve validated per-track overrides on top of the release defaults. */
export function settings(id: string): Settings {
  return { ...site, ...config.songs[id] };
}
/** Keep previous scoring cohorts separate, including historical baseline version 2. */
export function scoringVersion(id: string) {
  const s = settings(id);
  const key = (p: Settings) =>
    [
      p.tolerance,
      p.attack,
      p.pitchWeight,
      p.timingWeight,
      p.durationWeight,
      p.gate,
      p.clarity,
    ].join("/");
  return key(s) === key(defaults) ? 2 : "2/" + key(s);
}
/** Set root tokens without executing owner-supplied markup or CSS. */
export function applySite() {
  const root = document.documentElement;
  root.style.fontFamily =
    site.font === "system"
      ? "system-ui,sans-serif"
      : site.font === "Heebo"
        ? '"Heebo Variable", sans-serif'
        : "";
  root.dataset.mobile = site.mobile;
  root.dataset.motion = String(site.motion);
  for (const [key, value] of Object.entries({
    accent: site.accent,
    "light-ink": site.lightInk,
    light: site.paper,
    night: site.night,
    highlight: site.highlight,
    "lyric-size": String(site.lyricSize / 100),
    icon: site.icon / 16 + "em",
    "control-radius": site.radius + "px",
    "space-4": site.spacing + "px",
    width: site.width + "px",
  }))
    root.style.setProperty("--" + key, value);
  document.title = site.brand + " • " + site.titleEn;
  document.querySelector<HTMLLinkElement>('link[rel="icon"]')!.href =
    site.favicon;
}
