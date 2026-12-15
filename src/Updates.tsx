/** Compare the compiled release with the separately deployed no-store manifest. */
import { useEffect, useState } from "react";
import { newer, read, save } from "./core";
import release from "../public/version.json";
import type { Translate } from "./Results";
/** Wait out active gameplay before offering a five-second notification and reload.
 * A persistent guard prevents reload loops when the CDN still serves an old HTML file. */
export function Updates({ busy, t }: { busy: boolean; t: Translate }) {
  const [pending, set] = useState("");
  const [visible, show] = useState(false);
  useEffect(() => {
    async function check() {
      try {
        const { version } = await fetch("/version.json?ts=" + Date.now(), {
          cache: "no-store",
        }).then((r) => r.json());
        if (newer(version, release.version) && read("reloaded", "") !== version)
          set(version);
      } catch {
        /* An offline player can continue the installed release. */
      }
    }
    void check();
    const timer = setInterval(check, 120000);
    window.addEventListener("focus", check);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", check);
    };
  }, []);
  useEffect(() => {
    if (!pending || busy) return;
    show(read("notice", "") !== pending);
    save("notice", pending);
    const timer = setTimeout(() => {
      show(false);
      if (save("reloaded", pending)) location.reload();
    }, 5000);
    return () => clearTimeout(timer);
  }, [pending, busy]);
  return visible && !busy ? (
    <aside role="status">
      {t("Updating to", "מעדכן לגרסה")} {pending}
    </aside>
  ) : null;
}
