/** Local capability-scoped client. Dynamic owner text passes through esc before rendering. */
const $ = (q) => document.querySelector(q),
  all = (q) => [...document.querySelectorAll(q)];
const esc = (x) =>
  String(x ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
let he = localStorage.lang === "he",
  light = localStorage.theme === "light",
  S,
  page = "home",
  current = "",
  selected = new Set(),
  scope = "",
  advanced = false,
  filter = "",
  timer,
  dirty = false,
  busy = false,
  saving = Promise.resolve(),
  preset = "full",
  gap = 3;
const t = (en, il) => (he ? il : en);
const paths = {
  home: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  songs: "M9 17V5l12-3v14M9 17a3 3 0 1 1-3-3h3M21 16a3 3 0 1 1-3-3h3",
  artists:
    "M16 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M9 3a4 4 0 1 0 .01 0M17 4a4 4 0 0 1 0 7M18 15q4 0 4 6",
  albums: "M12 2a10 10 0 1 0 .001 0M12 9a3 3 0 1 0 .001 0M5 12a7 7 0 0 1 7-7",
  import: "M12 16V3m-6 6 6-6 6 6M3 15v6h18v-6",
  process: "M2 9v6m4-9v12M10 2v20m4-17v14m4-12v10m4-7v4",
  settings:
    "M4 6h6m4 0h6M4 12h10m4 0h2M4 18h2m4 0h10M10 4v4h4V4zM14 10v4h4v-4zM6 16v4h4v-4z",
  preview: "M2 4h20v14H2zM9 22h6M12 18v4",
  release: "M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
  backups: "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v6l4 2",
  undo: "M9 5 3 11l6 6M3 11h11q7 0 7 8",
  redo: "M15 5l6 6-6 6m6-6H10q-7 0-7 8",
  light: "M12 3a9 9 0 1 0 .01 0M12 3v18",
  check: "M3 12l6 6L21 5",
  add: "M12 4v16M4 12h16",
};
const icon = (k) =>
  `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const names = () => ({
  home: t("Overview", "סקירה"),
  albums: t("Albums", "אלבומים"),
  songs: t("Songs", "שירים"),
  artists: t("Artists", "אמנים"),
  import: t("Import", "ייבוא"),
  process: t("Audio processing", "עיבוד שמע"),
  settings: t("Site settings", "הגדרות האתר"),
  preview: t("Preview", "תצוגה מקדימה"),
  release: t("Publish", "פרסום"),
  backups: t("Recovery", "שחזור"),
});
const btn = (id, label, cls = "", ico = "", extra = "") =>
  `<button data-act="${id}" class="${cls}" ${extra}>${ico ? icon(ico) : ""}${label}</button>`;
const opt = (value, name, sel) =>
  `<option value="${esc(value)}" ${sel === value ? "selected" : ""}>${esc(name)}</option>`;
const options = (rows, id, empty) =>
  opt("", empty, id) + rows.map((a) => opt(a.id, a.title, id)).join("");
const input = (id, label, value = "", extra = "") =>
  `<label>${label}<input id="${id}" value="${esc(value)}" ${extra}></label>`;
const check = (id, label, value = false) =>
  `<label><input id="${id}" type="checkbox" ${value ? "checked" : ""}>${label}</label>`;
const upload = (role, label, accept = "", extra = "") =>
  `<label class="upload">${icon("import")}${label}<input data-upload="${role}" type="file" accept="${accept}" ${extra}></label>`;
const art = ".svg,.png,.jpg,.jpeg,.webp",
  audio = ".mp3,.ogg,.wav,.flac";
const words = (rows) => rows.map((r) => r.join("\t")).join("\n");
const albums = (id = "") =>
  `<label>${t("Album", "אלבום")}<select id="album">${options(S.albums, id, t("Singles", "סינגלים"))}</select></label>`;
const report = (msg = "", error = false) => {
  $("#status").className = error ? "error" : "";
  $("#status").textContent = msg;
};
const failure = (err) => {
  report(t("Check and retry · ", "בדקו ונסו שוב · ") + err.message, true);
  $("#status").scrollIntoView({ block: "nearest" });
};
async function ask(title, phrase = "") {
  const d = $("dialog");
  d.querySelector("h2").textContent = title;
  d.querySelector("p").textContent = phrase
    ? t("Type exactly · ", "הקלידו בדיוק · ") + phrase
    : t("You can undo this draft change.", "ניתן לבטל את השינוי בטיוטה.");
  const box = d.querySelector("input");
  box.hidden = !phrase;
  box.value = "";
  d.querySelector("[value=cancel]").textContent = t("Cancel", "ביטול");
  d.querySelector("[value=yes]").textContent = t("Confirm", "אישור");
  d.returnValue = "cancel";
  d.showModal();
  await new Promise((resolve) => (d.onclose = resolve));
  return d.returnValue === "yes" && box.value === phrase;
}
async function request(route, options) {
  const res = await fetch(route, options);
  if (!res.headers.get("Content-Type")?.includes("application/json"))
    throw Error(
      t("Restart Studio and reopen its URL.", "הפעילו את סטודיו מחדש."),
    );
  const data = await res.json();
  if (!res.ok) throw Error(data.error);
  return data;
}
const send = (action, data = {}) =>
  request("action", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, revision: S.revision, ...data }),
  });
async function reload(redraw = true) {
  S = await request("state");
  selected = new Set(
    [...selected].filter((id) => S.songs.some((s) => s.id === id)),
  );
  if (scope && !S.songs.some((s) => s.id === scope)) scope = "";
  if (redraw) render();
}
function progress(job) {
  $("#status").className = job.error ? "error" : "";
  $("#status").innerHTML =
    `<div class="between"><strong>${esc(job.message)}</strong>${job.active && ["batch", "monitor"].includes(job.action) ? btn("cancel", t("Stop after step", "עצירה בתום השלב")) : ""}</div>${job.active ? `<progress ${job.total ? `max="${job.total}" value="${job.done}"` : ""}></progress>` : ""}`;
}
async function watch() {
  busy = true;
  $("article").inert = true;
  try {
    let job;
    do {
      job = await request("job");
      progress(job);
      if (job.active) await new Promise((r) => setTimeout(r, 600));
    } while (job.active);
    await reload();
    progress(job);
  } finally {
    busy = false;
    $("article").inert = false;
  }
}
async function run(action, data = {}) {
  const result = await send(action, data);
  if (result.started) await watch();
  else await reload();
  return result;
}
function top() {
  document.documentElement.lang = he ? "he" : "en";
  document.documentElement.dir = he ? "rtl" : "ltr";
  document.documentElement.className = light ? "light" : "";
  const nav = names();
  $("aside").innerHTML =
    `<div class="logo" dir="ltr">${icon("process")}<span>InvarBeat <b>Studio</b></span></div><nav>${Object.entries(
      nav,
    )
      .map(([k, v]) => btn("go-" + k, v, "", k, `aria-current="${page === k}"`))
      .join(
        "",
      )}</nav><footer>${btn("lang", he ? "EN" : "עברית")}${btn("theme", "", "", "light", `aria-label="${t("Theme", "ערכת נושא")}"`)}<small>v${esc(S.version)}</small></footer>`;
  $("header").innerHTML =
    `<div><small class="tag">${t("LOCAL WORKSPACE", "סביבת עבודה מקומית")}</small><h1>${nav[page]}</h1></div><div class="row"><small class="good" id="saved">${t("Draft saved", "הטיוטה נשמרה")}</small>${["undo", "redo"].map((k) => btn(k, "", "", k, `aria-label="${t(k, k === "undo" ? "ביטול" : "ביצוע חוזר")}" title="${t(k, k === "undo" ? "ביטול" : "ביצוע חוזר")}" ${S[k] ? "" : "disabled"}`)).join("")}${btn("go-preview", nav.preview, "primary", "preview")}</div>`;
}
const changes = () =>
  `<section class="stack"><div class="between"><h2>${t("Draft changes", "שינויים בטיוטה")}</h2><span class="pill">${S.changes.length}</span></div><div class="list">${S.changes.map((line) => `<div class="line"><span dir="auto">${esc(line)}</span></div>`).join("") || `<p>${t("Draft matches the current release.", "הטיוטה זהה לגרסה הנוכחית.")}</p>`}</div></section>`;
function home() {
  const stats = [
    ["songs", S.songs.length, t("Songs", "שירים")],
    ["albums", S.albums.length, names().albums],
    ["process", S.songs.filter((s) => s.ref).length, t("Karaoke", "קריוקי")],
  ];
  return `<div class="banner stack"><svg viewBox="0 0 150 80" aria-hidden="true">${Array.from(
    { length: 36 },
    (_, i) => {
      const y = 4 + Math.abs(Math.sin(i * 0.36) * Math.cos(i * 0.14)) * 32;
      return `<path d="M${4 + i * 4} ${40 - y}v${2 * y}"/>`;
    },
  ).join(
    "",
  )}</svg><h2>${t("Build your next release", "הכנת הגרסה הבאה")}</h2><p>${t("Pair recordings, sync lyrics and review your site before publishing.", "התאמת הקלטות, סנכרון מילים ובדיקת האתר לפני הפרסום.")}</p><div class="row">${btn("go-import", t("Import music", "ייבוא מוזיקה"), "primary", "add")}${btn("validate", t("Validate draft", "אימות טיוטה"), "", "check")}</div></div>
 <div class="stats">${stats.map(([k, n, label]) => `<section class="tile"><div><small>${label}</small><b>${n}</b></div>${icon(k)}</section>`).join("")}</div>
 <div class="grid">${changes()}<section><h2>${t("Local environment", "סביבה מקומית")}</h2>${Object.entries(
   S.environment,
 )
   .map(
     ([key, value]) =>
       `<div class="line"><span>${esc(key)}</span><b class="${value ? "good" : "danger"}">${value === true ? "✓" : value || t("Missing", "חסר")}</b></div>`,
   )
   .join("")}</section></div>`;
}
function picker(rows, multi) {
  return `<section class="stack">${input("search", t("Search titles, artists or categories", "חיפוש שירים, אמנים או קטגוריות"), filter, 'type="search"')}
 <div class="row">${multi ? btn("all", t("Select visible", "בחירת המוצגים")) + btn("none", t("Clear", "ניקוי")) : btn("new", t("New album", "אלבום חדש"), "", "add")}</div>
 <div class="list">${rows.map((r) => `<div class="line" data-search="${esc([r.title, r.artist, r.category].join(" ").toLowerCase())}">${multi ? `<input type="checkbox" aria-label="${esc(r.title)}" value="${r.id}" class="select" ${selected.has(r.id) ? "checked" : ""}>` : ""}${btn("pick", `<span dir="auto">${esc(r.title) || "—"}<small>${esc(r.artist)} ${r.hidden ? "◌" : ""} ${r.featured ? "★" : ""}</small></span>`, "pick " + (current === r.id ? "on" : ""), "", `value="${r.id}"`)}${multi ? `<small>${r.ref ? "♫" : r.listenOnly ? "◷" : "!"}</small>` : ""}</div>`).join("")}</div></section>`;
}
function editor() {
  const song = page === "songs",
    rows = song ? S.songs : S.albums;
  const r = rows.find((a) => a.id === current) || {};
  const role = (k, label) =>
    `<div class="stack">${upload(k, label, audio)}${r[k] ? `<audio controls preload="none" src="${esc(r[k].url.slice(1))}"></audio><small dir="auto">${esc(r[k].name)}</small>` : ""}</div>`;
  return `<div class="split">${picker(rows, song)}<div class="stack">${song && selected.size ? bulk() : ""}${
    !r.id && song
      ? `<section class="stack"><p>${t("Open a song or import a new single.", "פתחו שיר או ייבאו סינגל חדש.")}</p>${btn("go-import", names().import)}</section>`
      : `<section class="stack" id="editor">
 <div class="between"><h2>${song ? t("Song details", "פרטי השיר") : names().albums}</h2>${r.id ? `<div class="row">${btn("up", "↑") + btn("down", "↓") + btn("delete", t("Remove", "הסרה"), "danger")}</div>` : ""}</div>
 ${input("title", t("Title", "שם"), r.title, 'dir="auto"') + input("artist", t("Artist credit", "קרדיט לאמן"), r.artist, 'dir="auto"')}
 ${
   song
     ? `${albums(r.albumId)}${input("category", t("Category", "קטגוריה"), r.category)}<div class="row">${check("featured", t("Featured", "מומלץ"), r.featured) + check("hidden", t("Hidden", "מוסתר"), r.hidden) + check("listenOnly", t("Listen only", "האזנה בלבד"), r.listenOnly)}</div>
 <div class="row">${r.artwork ? `<img src="${esc(r.artwork.slice(1))}" alt="">${btn("clearArt", t("Remove cover", "הסרת עטיפה"))}` : ""}${upload("trackArt", t("Song cover", "עטיפת השיר"), art)}</div>
 <div class="grid">${role("original", t("Original", "מקור")) + role("back", t("Instrumental", "פלייבק"))}</div>
 <label>${t("Lyrics · plain lines or start / end / text separated by tabs", "מילים · שורות רגילות או התחלה, סיום וטקסט מופרדים בטאב")}<textarea id="lyrics" dir="auto">${esc(words(S.lyrics[r.id]))}</textarea></label>
 <div class="row">${btn("process-one", t("Process song", "עיבוד שיר"), "primary", "process") + btn("force", t("Replace timings", "החלפת תזמונים"))}</div>`
     : r.id
       ? `<div class="row">${r.artwork ? `<img src="${r.artwork.slice(1)}" alt="">${btn("clearArt", t("Remove cover", "הסרת עטיפה"))}` : ""}${upload("cover", t("Cover art", "עטיפה"), art)}</div>`
       : btn("create", t("Create album", "יצירת אלבום"), "primary")
 }
 </section>`
  }</div></div>`;
}
function artists() {
  const credits = [
    ...new Set([...S.songs, ...S.albums].map((r) => r.artist)),
  ].sort();
  return `<section class="stack"><p>${t("Rename matching credits across selected collections. Add artists by entering a new credit on a song or album.", "שינוי קרדיטים תואמים לפי בחירה. הוסיפו אמן בהזנת קרדיט חדש בשיר או באלבום.")}</p>
 ${credits
   .map((artist, i) => {
     const tracks = S.songs.filter((s) => s.artist === artist),
       albums = S.albums.filter((a) => a.artist === artist);
     return `<div class="line" data-credit="${esc(artist)}"><span>${input("artist-" + i, t("Credit", "קרדיט"), artist, 'dir="auto"')}<div class="row">${tracks.length ? check("tracks-" + i, tracks.length + " " + names().songs, true) : ""}${albums.length ? check("collections-" + i, albums.length + " " + names().albums, true) : ""}</div></span>${btn("rename", t("Apply…", "החלה…"), "", "", `value="${i}"`)}</div>`;
   })
   .join("")}</section>`;
}
function bulk() {
  return `<section class="stack"><h2>${t("Bulk edit", "עריכה קבוצתית")} · ${selected.size}</h2><p>${t("Use search and Select visible to rename an artist. Blank fields keep existing values.", "חפשו אמן ובחרו את המוצגים לשינוי שם. שדות ריקים לא ישתנו.")}</p>
 <div class="grid">${input("credit", t("New artist", "אמן חדש")) + input("genre", t("New category", "קטגוריה חדשה"))}</div><select id="assign">${opt("*", t("Keep albums", "ללא שינוי אלבום"), "*") + options(S.albums, "*", t("Singles", "סינגלים"))}</select>
 <details><summary>${t("Edit lyrics by track", "עריכת מילים לפי שיר")}</summary>${S.songs
   .filter((s) => selected.has(s.id))
   .map(
     (s) =>
       `<label>${esc(s.title)}<textarea dir="auto" data-song="${s.id}">${esc(words(S.lyrics[s.id]))}</textarea></label>`,
   )
   .join("")}</details>
 ${btn("bulk", t("Apply to selection", "החלה על הבחירה"))}</section>`;
}
function processing() {
  return `<div class="split">${picker(S.songs, true)}<div class="stack"><section class="stack"><h2>${t("Process selection", "עיבוד הבחירה")} · ${selected.size}</h2>
 <label>${t("Quality preset", "מצב עיבוד")}<select id="preset">${opt("full", t("Verified guide + missing lyric timings", "מדריך מאומת ותזמון מילים חסרות"), preset) + opt("guide", t("Guide only · no language model", "מדריך בלבד ללא מודל שפה"), preset) + opt("strict", t("Full + strict review gate", "מלא עם בדיקה מחמירה"), preset)}</select></label>
 ${input("gap", t("Report unvoiced gaps from (seconds)", "דיווח על הפסקות משניות"), gap, 'type="number" min="1" max="30"')}
 <p>${t("Existing guides are reused. Strict review flags correlation under 0.30 or voiced coverage under 5%. Gaps can include missed vocals.", "מדריכים קיימים נשמרים. בדיקה מחמירה מסמנת מתאם מתחת ל־0.30 או כיסוי מתחת ל־5%. הפסקות עשויות לכלול שירה שלא זוהתה.")}</p>
 ${btn("batch", t("Start batch", "התחלת עיבוד"), "primary", "process", selected.size ? "" : "disabled")}
 ${S.pending ? btn("resume", t("Retry unfinished songs", "חידוש עיבוד שירים שלא הושלמו")) : ""}</section>
 ${S.songs
   .filter((s) => S.reports[s.id])
   .map((s) => {
     const r = S.reports[s.id];
     return `<section><h3 dir="auto">${esc(s.title)}</h3><p>${r.coverage}% ${t("voiced", "קולי")} · ${r.offset}s · ${t("weakest correlation", "מתאם מינימלי")} ${r.weakest}</p><small>${t("Gaps", "הפסקות")} · ${r.gaps.map((a) => a.join("–")).join(", ") || "—"}</small></section>`;
   })
   .join("")}</div></div>`;
}
function importing() {
  return `<section class="stack"><h2>${t("Import recordings", "ייבוא הקלטות")}</h2><div class="grid">${albums() + input("fallback", t("Fallback artist", "אמן ברירת מחדל"))}</div>
 <p>${t("Use Artist - Title.mp3 and Title instrumental.mp3. Include Title.txt for lyrics. Select an empty album to attach a cover.", "השתמשו בשם אמן - שיר.mp3 ובשם שיר קריוקי.mp3. צרפו שיר.txt למילים. בחרו אלבום ללא עטיפה להוספת תמונה.")}</p>
 <div class="row">${check("auto", t("Process new pairs automatically", "עיבוד אוטומטי לזוגות חדשים"), true)}</div>
 <div class="drop" id="drop">${icon("import")}<h2>${t("Drop a ZIP, folder or files", "גררו קובץ ZIP, תיקייה או קבצים")}</h2><p>MP3 · WAV · FLAC · OGG · TXT · TSV · SVG · PNG · JPEG · WEBP</p><div class="row">${upload("import", t("Choose files", "בחירת קבצים"), audio + "," + art + ",.txt,.tsv,.zip", "multiple") + upload("import", t("Choose folder", "בחירת תיקייה"), "", "multiple webkitdirectory")}</div></div>
 ${btn("go-albums", t("Manage albums", "ניהול אלבומים"))}</section>`;
}
function fields() {
  const values = scope ? S.config.songs[scope] || {} : S.config.values,
    groups = {};
  for (const [key, f] of Object.entries(S.schema)) {
    const label = t(...f.label),
      group = t(...f.group);
    if ((scope && !f.song) || (!advanced && f.advanced)) continue;
    if (
      filter &&
      ![key, ...f.label, ...f.group].join(" ").toLowerCase().includes(filter)
    )
      continue;
    const base = (scope ? S.config.values[key] : undefined) ?? f.default,
      v = values[key] ?? base;
    const attr = `data-key="${key}" id="${key}"`;
    const desc =
      (scope ? t("Inherited", "ערך כללי") : t("Default", "ברירת מחדל")) +
      " · " +
      base +
      (f.min != null ? ` · ${f.min}–${f.max}` : "");
    const control =
      f.kind === "asset"
        ? `${upload(key, label, art)}${v.startsWith("/albums/") ? `<img src="${esc(v.slice(1))}" alt="">` : ""}`
        : f.kind === "select"
          ? `<select ${attr}>${f.options.map((o) => opt(o, o, v)).join("")}</select>`
          : f.kind === "boolean"
            ? `<input type="checkbox" ${attr} ${v ? "checked" : ""}>`
            : `<input ${attr} type="${f.kind}" value="${esc(v)}" ${f.kind === "number" ? `min="${f.min}" max="${f.max}"` : `maxlength="${key === "brand" ? 24 : 120}"`} required>`;
    (groups[group] ??= []).push(
      `<div class="field" title="${esc(f.hint ? t(...f.hint) : desc)}"><label for="${key}">${label}</label>${control}${f.hint ? `<small>${esc(t(...f.hint))}</small>` : ""}<div class="between"><small>${esc(desc)}</small>${btn("reset", t("Reset", "איפוס"), "", "", `value="${key}"`)}</div></div>`,
    );
  }
  return (
    Object.entries(groups)
      .map(
        ([name, items]) =>
          `<section class="stack"><h2>${name}</h2><div class="grid">${items.join("")}</div></section>`,
      )
      .join("") ||
    t("No matches. Try advanced mode.", "אין תוצאות. נסו מצב מתקדם.")
  );
}
function settings() {
  return `<section class="stack"><div class="between"><div class="row">${check("advanced", t("Advanced", "מתקדם"), advanced)}</div><div class="row">${upload("config", t("Import JSON", "ייבוא JSON"), ".json") + btn("export", t("Export JSON", "ייצוא JSON"))}</div></div>
 <div class="grid">${input("search", t("Search settings", "חיפוש הגדרות"), filter, 'type="search"')}<label>${t("Scope", "תחולה")}<select id="scope">${options(S.songs, scope, t("Global defaults", "ברירות מחדל כלליות"))}</select></label></div>
 <p>${t("Changes save automatically. Device preferences override initial values. Weights are relative. Enable live preview to see the website refresh after edits.", "השינויים נשמרים אוטומטית. העדפות המכשיר קודמות לערכי התחלה. המשקלים יחסיים. הפעילו תצוגה חיה לרענון האתר לאחר עריכה.")}</p>
 <div class="row">${check("live", t("Live preview", "תצוגה חיה"))}</div></section><div id="design"><div id="settings" class="stack">${fields()}</div><div id="frame"></div></div>`;
}
async function preview() {
  await send("preview");
  const target = $("#frame");
  if (target)
    target.innerHTML = `<iframe title="InvarBeat" src="${S.preview}/${scope && page === "settings" ? "?song=" + scope : ""}"></iframe>`;
}
function publish() {
  const next = S.version.split(".").map(Number);
  if (S.changes.some((s) => s.startsWith("+ "))) {
    next[1]++;
    next[2] = 0;
  } else next[2]++;
  const note = S.changes.length
    ? t("Update ", "עדכון ") + S.changes.slice(0, 4).join(" · ").slice(0, 430)
    : t("Maintenance release", "גרסת תחזוקה");
  return `${changes()}<section class="stack"><div class="between"><h2>${t("Release candidate", "מועמדת לפרסום")}</h2><span class="pill">${esc(S.branch)} · v${esc(S.version)}</span></div>
 ${input("version", t("Next version", "גרסה הבאה"), next.join(".")) + input("note", t("Changelog", "יומן שינויים"), note, 'maxlength="500"')}
 <p>${t("Check runs local tests and builds an isolated copy. Publishing repeats checks, backs up, commits and pushes to origin/main. Public hosting exposes media URLs.", "בדיקה מקומית מריצה בדיקות ובונה עותק מבודד. פרסום חוזר על הבדיקות, מגבה, יוצר קומיט ודוחף אל origin/main. אחסון ציבורי חושף קישורי מדיה.")}</p>
 <div class="row">${btn("validate", t("Validate", "אימות")) + btn("check", t("Test & build", "בדיקה ובנייה"), "primary", "check") + btn("publish", t("Commit & push…", "שמירה ודחיפה…"), "danger", "", S.branch === "main" ? "" : "disabled")}</div>
 ${S.branch === "main" ? "" : `<small>${t("Publishing requires main.", "פרסום מחייב עבודה בענף main.")}</small>`}</section>
 <section class="stack"><h2>Render</h2>${input("host", t("Public hostname", "שם מארח ציבורי"), "", 'placeholder="example.onrender.com"')}${btn("monitor", t("Monitor current version", "מעקב אחרי הגרסה הנוכחית"))}</section>`;
}
function recovery() {
  return `<section class="stack"><h2>${t("Local snapshots", "גיבויים מקומיים")}</h2><p>${t("Backups include audio, covers, settings and timing data. Restore into the draft, review, then publish a higher patch to roll back a deployment.", "הגיבויים כוללים שמע, עטיפות, הגדרות ותזמונים. שחזרו לטיוטה, בדקו ופרסמו גרסה גבוהה יותר כדי לחזור לאחור.")}</p>
 ${btn("backup", t("Create backup", "יצירת גיבוי"), "primary", "backups")}
 ${S.backups.map((name) => `<div class="line"><span dir="ltr">${esc(name)}</span>${btn("restore", t("Restore…", "שחזור…"), "", "", `value="${esc(name)}"`)}</div>`).join("")}</section>`;
}
function render() {
  top();
  const views = {
    home,
    albums: editor,
    songs: editor,
    artists,
    process: processing,
    import: importing,
    settings,
    release: publish,
    backups: recovery,
    preview: () =>
      `<div class="row">${btn("phone", t("Mobile / desktop", "נייד / מחשב"))}<a href="${S.preview}/" rel="noreferrer" target="_blank">${t("Open full site", "פתיחת האתר")}</a></div><div id="frame"></div>`,
  };
  $("article").innerHTML = views[page]();
  if (page === "preview") preview().catch(failure);
  search();
  if ($("#drop")) {
    const box = $("#drop");
    box.ondragover = (e) => {
      e.preventDefault();
      box.classList.add("over");
    };
    box.ondragleave = () => box.classList.remove("over");
    box.ondrop = (e) => {
      e.preventDefault();
      box.classList.remove("over");
      const entries = Array.from(e.dataTransfer.items, (i) =>
        i.webkitGetAsEntry?.(),
      ).filter(Boolean);
      const files = [...e.dataTransfer.files];
      guard(async () =>
        uploads(
          "import",
          entries.length
            ? (await Promise.all(entries.map(walk))).flat()
            : files,
        ),
      );
    };
  }
}
async function walk(entry) {
  if (entry.isFile) return [await new Promise((ok, no) => entry.file(ok, no))];
  const reader = entry.createReader(),
    result = [];
  while (true) {
    const batch = await new Promise((ok, no) => reader.readEntries(ok, no));
    if (!batch.length) return result;
    for (const item of batch) result.push(...(await walk(item)));
  }
}
function search() {
  for (const row of all("[data-search]"))
    row.hidden = !row.dataset.search.includes(filter);
}
async function uploads(role, files) {
  await flush();
  if (role === "config") {
    const config = JSON.parse(await files[0].text());
    if (await ask(t("Replace site settings?", "להחליף את הגדרות האתר?")))
      await run("config", { config });
    return;
  }
  if (
    ["original", "back"].includes(role) &&
    !(await ask(
      t(
        "Replace audio and clear prior timing for this pair?",
        "להחליף שמע ולאפס תזמונים לזוג?",
      ),
    ))
  )
    return;
  const uploaded = [];
  for (const file of files) {
    if (
      !/\.(zip|mp3|wav|flac|ogg|txt|tsv|webp|png|jpe?g|svg)$/i.test(file.name)
    )
      continue;
    report(`${uploaded.length + 1}/${files.length} · ${file.name}`);
    uploaded.push(
      await request("upload", {
        method: "POST",
        headers: { "X-Name": encodeURIComponent(file.name) },
        body: file,
      }),
    );
  }
  if (!uploaded.length)
    throw Error(t("No supported files", "אין קבצים נתמכים"));
  if (role !== "import") {
    await run("asset", { role, id: current, files: uploaded });
    report();
    return;
  }
  const auto = $("#auto").checked;
  const result = await run("import", {
    album: $("#album").value,
    artist: $("#fallback").value,
    files: uploaded,
  });
  const ids = result.ids.filter(
    (id) => !S.songs.find((s) => s.id === id).listenOnly,
  );
  selected = new Set(ids);
  if (auto && ids.length) await run("batch", { ids });
  const msg = `${t("Imported", "יובאו")} · ${result.ids.length}\n${t("Skipped or duplicate", "דילוג או כפילות")} · ${result.skipped.join(", ") || "—"}`;
  if (auto && ids.length) $("#status").append("\n" + msg);
  else report(msg);
}
function metadata() {
  const changes = { title: $("#title").value, artist: $("#artist").value };
  const data = {
    kind: page === "songs" ? "song" : "album",
    ids: [current],
    changes,
  };
  if (page === "songs") {
    Object.assign(changes, {
      albumId: $("#album").value,
      category: $("#category").value,
    });
    for (const k of ["hidden", "featured", "listenOnly"])
      changes[k] = $("#" + k).checked;
    if ($("#lyrics").value !== words(S.lyrics[current]))
      data.lyrics = { [current]: $("#lyrics").value };
  }
  return data;
}
function queue() {
  dirty = true;
  $("#saved").textContent = t("Saving…", "שומר…");
  clearTimeout(timer);
  timer = setTimeout(() => flush().catch(failure), 500);
}
async function flush() {
  clearTimeout(timer);
  if (!dirty) return saving;
  const isConfig = page === "settings";
  const data = isConfig ? { config: structuredClone(S.config) } : metadata();
  if (isConfig) {
    const values = scope
      ? (data.config.songs[scope] ??= {})
      : data.config.values;
    for (const el of all("[data-key]")) {
      if (!el.reportValidity())
        throw Error(t("Correct this setting.", "תקנו את ההגדרה."));
      if (!el.dataset.changed) continue;
      values[el.dataset.key] =
        el.type === "checkbox"
          ? el.checked
          : el.type === "number"
            ? el.valueAsNumber
            : el.value;
    }
  }
  dirty = false;
  saving = saving
    .catch(() => {})
    .then(async () => {
      await send(isConfig ? "config" : "update", data);
      await reload(false);
      if (!dirty) {
        report();
        top();
        if (current && (page === "songs" || page === "albums")) {
          const old = $(".pick.on span");
          const row = (page === "songs" ? S.songs : S.albums).find(
            (r) => r.id === current,
          );
          if (old && row) {
            old.innerHTML =
              esc(row.title) +
              `<small>${esc(row.artist)} ${row.hidden ? "◌" : ""} ${row.featured ? "★" : ""}</small>`;
            old.closest("[data-search]").dataset.search = [
              row.title,
              row.artist,
              row.category,
            ]
              .join(" ")
              .toLowerCase();
          }
        }
        if ($("#live")?.checked) await preview();
      }
    })
    .catch((e) => {
      dirty = true;
      $("#saved").textContent = t("Unsaved", "לא נשמר");
      throw e;
    });
  return saving;
}
async function click(button) {
  const id = button.dataset.act;
  if (id === "cancel") {
    await send("cancel");
    return;
  }
  await flush();
  report();
  const kind = page === "songs" ? "song" : "album",
    ids = [...selected];
  if (id.startsWith("go-")) {
    page = id.slice(3);
    filter = "";
    current =
      page === "songs"
        ? S.songs[0]?.id
        : page === "albums"
          ? S.albums[0]?.id
          : "";
    render();
    window.scrollTo(0, 0);
    return;
  }
  if (id === "lang") {
    he = !he;
    localStorage.lang = he ? "he" : "en";
    render();
  }
  if (id === "theme") {
    light = !light;
    localStorage.theme = light ? "light" : "dark";
    top();
  }
  if (["undo", "redo", "validate", "backup"].includes(id)) await run(id);
  if (id === "phone") $("iframe")?.classList.toggle("phone");
  if (id === "pick" || id === "new") {
    current = button.value || "";
    if (page === "process")
      selected.has(current) ? selected.delete(current) : selected.add(current);
    render();
  }
  if (id === "all" || id === "none") {
    selected = new Set(
      id === "none"
        ? []
        : all(".line:not([hidden]) .select").map((e) => e.value),
    );
    render();
  }
  if (id === "create") {
    if (!$("#title").value.trim())
      throw Error(t("Enter an album title.", "הזינו שם אלבום."));
    await run("update", metadata());
    current = S.albums.at(-1).id;
    render();
  }
  if (["delete", "up", "down", "clearArt"].includes(id)) {
    if (
      id === "delete" &&
      !(await ask(t("Remove from draft?", "להסיר מהטיוטה?")))
    )
      return;
    const op =
      id === "delete"
        ? { delete: true }
        : id === "clearArt"
          ? { changes: { clearArt: true } }
          : { move: id === "up" ? -1 : 1 };
    await run("update", { kind, ids: [current], ...op });
  }
  if (id === "rename") {
    const i = button.value,
      after = $("#artist-" + i).value.trim(),
      before = button.closest("[data-credit]").dataset.credit;
    const targets = [];
    if ($("#tracks-" + i)?.checked) targets.push("song");
    if ($("#collections-" + i)?.checked) targets.push("album");
    if (!after || !targets.length)
      throw Error(
        t("Enter a credit and choose a target.", "יש לבחור יעד ולמלא קרדיט."),
      );
    if (await ask(before + " → " + after + "?"))
      await run("artist", { before, after, targets });
  }
  if (id === "bulk") {
    const changes = {},
      lyrics = {};
    if ($("#credit").value) changes.artist = $("#credit").value;
    if ($("#genre").value) changes.category = $("#genre").value;
    if ($("#assign").value !== "*") changes.albumId = $("#assign").value;
    for (const box of all("[data-song]"))
      if (box.value !== words(S.lyrics[box.dataset.song]))
        lyrics[box.dataset.song] = box.value;
    await run("update", { kind: "song", ids, changes, lyrics });
  }
  if (["batch", "process-one", "force", "resume"].includes(id)) {
    if (
      id === "force" &&
      !(await ask(
        t(
          "Replace all lyric timing using the local models?",
          "להחליף את כל התזמונים בעזרת המודלים המקומיים?",
        ),
      ))
    )
      return;
    await run("batch", {
      ids: id === "batch" ? ids : [current],
      preset: id === "batch" ? preset : "full",
      gap,
      force: id === "force",
      resume: id === "resume",
    });
  }
  if (id === "reset") {
    const config = structuredClone(S.config);
    delete (scope ? config.songs[scope] || {} : config.values)[button.value];
    if (scope && !Object.keys(config.songs[scope] || {}).length)
      delete config.songs[scope];
    await run("config", { config });
  }
  if (id === "export") {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(S.config, null, 2)], {
        type: "application/json",
      }),
    );
    link.download = "invarbeat-site.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  }
  if (
    id === "restore" &&
    (await ask(
      t("Restore this backup into the draft?", "לשחזר את הגיבוי לטיוטה?"),
    ))
  )
    await run(id, { name: button.value });
  if (id === "monitor") await run(id, { host: $("#host").value.trim() });
  if (id === "check" || id === "publish") {
    const version = $("#version").value,
      note = $("#note").value,
      confirmation = "PUSH origin/main " + version;
    if (
      id === "publish" &&
      !(await ask(
        t(
          "Commit and push to origin/main?",
          "ליצור קומיט ולדחוף אל origin/main?",
        ),
        confirmation,
      ))
    )
      return;
    await run(id, { version, note, confirmation });
  }
}
let acting = false;
async function guard(fn) {
  if (acting || busy) return;
  acting = true;
  try {
    await fn();
  } catch (e) {
    failure(e);
  } finally {
    acting = false;
  }
}
document.addEventListener("click", (e) => {
  const button = e.target.closest("[data-act]");
  if (button?.dataset.act === "cancel") send("cancel").catch(failure);
  else if (button) guard(() => click(button));
});
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.id === "search") {
    filter = el.value.toLowerCase();
    if (page === "settings") {
      flush()
        .then(() => {
          if (page === "settings" && !dirty)
            $("#settings").innerHTML = fields();
        })
        .catch(failure);
    } else search();
    return;
  }
  if (el.dataset.key) {
    el.dataset.changed = "yes";
    queue();
  }
  if (el.closest("#editor") && current && !el.dataset.upload) queue();
});
document.addEventListener("change", (e) => {
  const el = e.target;
  guard(async () => {
    if (el.dataset.upload && el.files.length)
      return uploads(el.dataset.upload, [...el.files]);
    if (el.classList.contains("select")) {
      await flush();
      el.checked ? selected.add(el.value) : selected.delete(el.value);
      render();
    }
    if (el.id === "advanced" || el.id === "scope") {
      await flush();
      advanced = $("#advanced").checked;
      scope = $("#scope").value;
      $("#settings").innerHTML = fields();
      if ($("#live").checked) await preview();
    }
    if (el.id === "live") {
      await flush();
      $("#design").classList.toggle("live", el.checked);
      if (el.checked) await preview();
      else $("#frame").replaceChildren();
    }
    if (el.id === "gap") gap = el.valueAsNumber;
    if (el.id === "preset") preset = el.value;
  });
});
window.addEventListener("beforeunload", (e) => {
  if (dirty || $("#saved")?.textContent === t("Saving…", "שומר…")) {
    e.preventDefault();
    e.returnValue = "";
  }
});
try {
  await reload();
  if (S.job.active) await watch();
} catch (e) {
  failure(e);
}
