/** Stamp the worker and give each release an HTML URL with a distinct CDN key. */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";

const release = JSON.parse(readFileSync("dist/version.json", "utf8")).version;
if (!/^\d+\.\d+\.\d+$/.test(release))
  throw new Error("Invalid release version");
const html = readFileSync("dist/index.html", "utf8").replace(
  "</head>",
  '<meta name="invarbeat-release" content="' + release + '" /></head>',
);
const dir = "dist/releases/" + release;
mkdirSync(dir, { recursive: true });
writeFileSync(dir + "/index.html", html);
writeFileSync("dist/index.html", html);
const worker = readFileSync("dist/sw.js", "utf8");
writeFileSync("dist/sw.js", worker.replace("__INVARBEAT_RELEASE__", release));
