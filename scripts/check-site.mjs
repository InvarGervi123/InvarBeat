/** Fail closed on invalid checked-in settings even on static hosts without Python. */
import { readFileSync, existsSync } from "node:fs";
import schema from "../src/site-schema.json" with { type: "json" };
const read = (name) => JSON.parse(readFileSync("public/" + name, "utf8"));
const object = (x) => x && typeof x === "object" && !Array.isArray(x);
const config = read("site.json");
if (
  config.version !== 1 ||
  !object(config.songs) ||
  !object(config.values) ||
  Object.keys(config).length !== 3
)
  throw Error("Invalid site configuration");
const ids = new Set(read("catalog.json").map((s) => s.id));
function validate(values, song = false) {
  if (!object(values)) throw Error("Expected settings object");
  for (const [key, v] of Object.entries(values)) {
    const f = schema[key];
    const ok =
      Object.hasOwn(schema, key) &&
      (!song || f.song) &&
      typeof v === typeof f.default &&
      {
        number: () => Number.isInteger(v) && v >= f.min && v <= f.max,
        boolean: () => true,
        select: () => f.options.includes(v),
        color: () => /^#[0-9a-f]{6}$/i.test(v),
        asset: () =>
          v === f.default ||
          (/^\/albums\/[a-f0-9]{16}\.(svg|png|webp|jpe?g)$/.test(v) &&
            existsSync("public" + v)),
        text: () => !!v.trim() && [...v].length <= (key === "brand" ? 24 : 120),
      }[f.kind]();
    if (!ok) throw Error("Invalid site setting " + key);
  }
}
validate(config.values);
for (const [id, values] of Object.entries(config.songs)) {
  if (!ids.has(id)) throw Error("Unknown song " + id);
  validate(values, true);
}
