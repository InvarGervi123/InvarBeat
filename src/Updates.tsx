/** Detect newer deployments without reloading live karaoke or result exports. */
import { useEffect, useState } from "react";
import { newer } from "./core";
import release from "../public/version.json";
import type { Translate } from "./Results";

/** Restore the normal route after loading the confirmed, versioned entry page. */
export function restoreReleaseRoute() {
  if (location.pathname === "/releases/" + release.version + "/index.html")
    history.replaceState(
      history.state,
      "",
      "/" + location.search + location.hash,
    );
}

/** Poll fresh metadata, then verify the versioned HTML before announcing a reload. */
export function Updates({ busy, t }: { busy: boolean; t: Translate }) {
  const [pending, set] = useState("");
  const [visible, show] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      if (document.hidden) return;
      try {
        const response = await fetch("/version.json?ts=" + Date.now(), {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) return;
        const { version } = await response.json();
        if (typeof version === "string" && newer(version, release.version))
          set((previous) =>
            newer(version, previous || release.version) ? version : previous,
          );
        if ("serviceWorker" in navigator)
          void navigator.serviceWorker
            .getRegistration()
            .then((registration) => registration?.update())
            .catch(() => {});
      } catch {
        /* Offline players continue on their current release. */
      }
    }
    void check();
    const interval = setInterval(check, 120000);
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      controller.abort();
      clearInterval(interval);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, []);
  useEffect(() => {
    show(false);
    if (!pending || busy) return;
    const path = "/releases/" + pending + "/index.html";
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function verify() {
      try {
        const response = await fetch(path, {
          cache: "no-store",
          signal: controller.signal,
        });
        const markup = response.ok ? await response.text() : "";
        const doc = new DOMParser().parseFromString(markup, "text/html");
        const version = doc
          .querySelector('meta[name="invarbeat-release"]')
          ?.getAttribute("content");
        if (controller.signal.aborted) return;
        if (version === pending) {
          show(true);
          timer = setTimeout(() => {
            location.replace(path + location.search + location.hash);
          }, 5000);
          return;
        }
      } catch {
        if (controller.signal.aborted) return;
      }
      // A stale edge response may have metadata and HTML from different deploys.
      timer = setTimeout(verify, 30000);
    }
    void verify();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [pending, busy]);
  return visible && !busy ? (
    <aside role="status">
      {t("Updating to", "מעדכן לגרסה")} {pending}
    </aside>
  ) : null;
}
