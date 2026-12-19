const strings = {
  en: {
    app: "InvarBeat · Lyrics Sync", original: "Original recording", stamp: "Stamp next · Space",
    markEnd: "Mark end · E", undo: "Undo", keys: "Select a line to correct it. Space marks its start and closes the previous open line. E marks an exact end. R replays the selection.",
    lines: "Lyrics", selected: "Selected line", replay: "Replay · R", start: "Start (s)", end: "End (s)",
    set: "Confirm timing", clear: "Clear mark", words: "Word timings", retry: "Align again",
    confirmed: "Confirmed", open: "Start marked", proposal: "Automatic proposal", draft: "Draft timing",
    untimed: "Untimed", review: "Review", use: "Use timing", acoustic: "Acoustic", estimate: "Estimate",
    pending: "Aligning words…", ready: "Acoustic word spans and display estimates", fallback: "Display estimates · no supported acoustic spans",
    missing: "Confirm the line bounds to align words.", failed: "Word alignment could not run. Review any display estimates.",
    saved: "Progress saved", apply: "Use Apply confirmed timings in Album Manager to copy the reviewed lines into the draft.",
    originalOnly: "Progress is on the original clock. Verify the audio pair before applying it to the karaoke draft.",
    time: "Enter a time within the original recording.", order: "Timings must increase in lyric order and cannot overlap. Undo or correct a neighboring mark.",
    line: "This line has no saved timing to use.", startError: "Mark a start before marking an end.",
    save: "Progress could not be saved.", closed: "Reopen Lyrics Sync from Album Manager.", audioError: "The browser could not play this recording.",
    seekWait: "Wait for the seek to finish.", action: "Could not save that action.",
  },
  he: {
    app: "InvarBeat · סנכרון מילים", original: "ההקלטה המקורית", stamp: "סימון השורה הבאה · רווח",
    markEnd: "סימון סיום · E", undo: "ביטול", keys: "בחרו שורה כדי לתקן אותה. רווח מסמן את תחילתה וסוגר את השורה הפתוחה הקודמת. E מסמן סיום מדויק. R מנגן שוב את הבחירה.",
    lines: "מילות השיר", selected: "השורה הנבחרת", replay: "ניגון חוזר · R", start: "התחלה (שניות)", end: "סיום (שניות)",
    set: "אישור תזמון", clear: "ניקוי סימון", words: "תזמוני מילים", retry: "סנכרון חוזר",
    confirmed: "אושר", open: "ההתחלה סומנה", proposal: "הצעה אוטומטית", draft: "תזמון בטיוטה",
    untimed: "ללא תזמון", review: "בדיקה", use: "שימוש בתזמון", acoustic: "לפי ההקלטה", estimate: "הערכה",
    pending: "מתבצע סנכרון מילים…", ready: "תזמונים לפי ההקלטה והערכות לתצוגה", fallback: "הערכות לתצוגה · טרם נמצאו תזמונים לפי ההקלטה",
    missing: "אשרו את גבולות השורה כדי לסנכרן מילים.", failed: "סנכרון המילים נכשל. אפשר לבדוק את הערכות התצוגה.",
    saved: "ההתקדמות נשמרה", apply: "כדי להעתיק שורות שנבדקו לטיוטה, בחרו ״החלת תזמונים מאושרים״ במנהל האלבומים.",
    originalOnly: "ההתקדמות נשמרת לפי זמן ההקלטה המקורית. יש לאמת את זוג ההקלטות לפני ההחלה על טיוטת הקריוקי.",
    time: "יש להזין זמן בתחום ההקלטה המקורית.", order: "הזמנים צריכים לעלות לפי סדר השורות וללא חפיפה. בטלו או תקנו סימון סמוך.",
    line: "אין לשורה זו תזמון שמור.", startError: "יש לסמן התחלה לפני סימון הסיום.",
    save: "לא ניתן לשמור את ההתקדמות.", closed: "פתחו מחדש את סנכרון המילים ממנהל האלבומים.", audioError: "הדפדפן לא הצליח לנגן את ההקלטה.",
    seekWait: "המתינו לסיום המעבר.", action: "לא ניתן לשמור את הפעולה.",
  },
};

const byId = id => document.getElementById(id);
const audio = byId("audio");
let lang = navigator.language.startsWith("he") ? "he" : "en";
let state, pending = 0, revision = 0, replayEnd = null, lastPosition = 0;
let queue = Promise.resolve();
let notice = "", listKey = "", detailKey = "", wordKey = "";
const label = key => strings[lang][key] || strings[lang].action;
const seconds = time => time == null ? "" : time.toFixed(3);
const spanLabel = ([a, b]) => seconds(a) + (b == null ? " →" : " – " + seconds(b));
const playhead = () => Math.min(audio.currentTime, state.duration);

function message(key) {
  notice = key;
  byId("notice").textContent = key ? label(key) : "";
}

async function getState() {
  const response = await fetch("state");
  if (!response.ok) throw Error("closed");
  return response.json();
}

function action(payload, silent = false) {
  pending++;
  revision++;
  queue = queue.then(async () => {
    const response = await fetch("state", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw Error(data.error || "save");
    state = data;
    if (!silent) message("saved");
    render();
  }).catch(error => {
    message(error.message === "start" ? "startError" : error.message in strings[lang] ? error.message : "closed");
  }).finally(() => { pending--; });
  return queue;
}

function translate() {
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "he" ? "rtl" : "ltr";
  byId("language").textContent = lang === "he" ? "English" : "עברית";
  for (const node of document.querySelectorAll("[data-label]")) node.textContent = label(node.dataset.label);
  listKey = wordKey = "";
  message(notice);
  if (state) {
    render();
    showProposals();
  }
}

function button(text, callback) {
  const node = document.createElement("button");
  node.type = "button";
  node.textContent = text;
  node.onclick = callback;
  return node;
}

function seek(time) {
  audio.currentTime = Math.max(0, Math.min(time, Number.isFinite(audio.duration) ? audio.duration : state.duration));
}

function replay(bounds) {
  if (!state) return;
  const current = state.cursor;
  const marks = bounds || state.timings[current] || state.proposals[current] || state.draftTimes[current];
  if (!marks) return;
  replayEnd = marks[1] == null ? null : marks[1] + .25;
  seek(marks[0] - .65);
  audio.play().catch(() => message("audioError"));
}

function stamp(op) {
  if (!state || audio.readyState === 0) return;
  if (audio.seeking) { message("seekWait"); return; }
  action({op, time: playhead()});
}

function showProposals() {
  const container = byId("proposals");
  container.replaceChildren();
  for (const [source, map] of [["proposal", state.proposals], ["draft", state.draftTimes]]) {
    const span = map[state.cursor];
    if (!span) continue;
    const row = document.createElement("div");
    row.className = "proposal";
    const top = document.createElement("div");
    top.className = "between";
    const name = document.createElement("strong");
    name.textContent = label(source);
    const time = document.createElement("span");
    time.className = "stamp";
    time.dir = "ltr";
    time.textContent = spanLabel(span);
    top.append(name, time);
    const commands = document.createElement("div");
    commands.className = "bar";
    commands.append(button(label("review"), () => replay(span)), button(label("use"), () => action({op: "accept", source})));
    row.append(top, commands);
    container.append(row);
  }
}

function render() {
  const {cursor, lyrics, timings, proposals, draftTimes, wordResults} = state;
  byId("title").textContent = state.title;
  const complete = Object.values(timings).filter(span => span[1] != null).length;
  byId("progress").textContent = complete + " / " + lyrics.length + " · " + label("confirmed");
  byId("undo").disabled = !state.canUndo;
  byId("apply-hint").textContent = label(state.canApply ? "apply" : "originalOnly");
  const signature = JSON.stringify([cursor, timings]);
  if (signature !== listKey) {
    listKey = signature;
    byId("lines").replaceChildren(...lyrics.map((text, i) => {
      const line = document.createElement("li");
      const cue = button("", () => action({op: "cursor", index: i}, true));
      cue.className = "cue";
      cue.setAttribute("aria-current", String(cursor === i));
      const number = document.createElement("span");
      number.className = "cue-no";
      number.textContent = i + 1;
      const body = document.createElement("span");
      const lyric = document.createElement("bdi");
      lyric.textContent = text;
      const tag = document.createElement("span");
      tag.className = "cue-status";
      const saved = timings[i], span = saved || proposals[i] || draftTimes[i];
      const status = saved ? saved[1] == null ? "open" : "confirmed" : proposals[i] ? "proposal" : draftTimes[i] ? "draft" : "untimed";
      tag.textContent = label(status) + (span ? " · " + spanLabel(span) : "");
      body.append(lyric, tag);
      cue.append(number, body);
      line.append(cue);
      return line;
    }));
    byId("lines").querySelector('[aria-current="true"]')?.scrollIntoView({block: "nearest"});
  }
  const detail = JSON.stringify([cursor, timings[cursor]]);
  if (detail !== detailKey) {
    detailKey = detail;
    byId("lyric").textContent = lyrics[cursor];
    const span = timings[cursor] || proposals[cursor] || draftTimes[cursor] || [];
    byId("start").value = seconds(span[0]);
    byId("end").value = seconds(span[1]);
    byId("clear").disabled = !timings[cursor];
    byId("replay").disabled = !(timings[cursor] || proposals[cursor] || draftTimes[cursor]);
    showProposals();
  }
  const words = wordResults[cursor];
  byId("retry").disabled = !complete || state.working;
  byId("word-note").textContent = label(state.wordError ? "failed" : words ? (words.words.length ? "ready" : "fallback") :
    timings[cursor]?.[1] != null ? "pending" : "missing");
  const wordSignature = JSON.stringify([cursor, words]);
  if (wordSignature !== wordKey) {
    wordKey = wordSignature;
    const tokens = lyrics[cursor].match(/\S+/g) || [];
    const spans = words ? [...words.words.map(row => [row, "acoustic"]), ...words.estimates.map(row => [row, "estimate"])] : [];
    byId("words").replaceChildren(...spans.sort((a, b) => a[0][0] - b[0][0]).map(([[i, a, b], kind]) => {
      const item = document.createElement("li");
      const play = button("", () => replay([a, b]));
      play.className = kind;
      play.dataset.start = a;
      play.dataset.end = b;
      const token = document.createElement("bdi");
      token.textContent = tokens[i];
      const time = document.createElement("span");
      time.className = "stamp";
      time.textContent = label(kind) + " · " + seconds(a);
      play.append(token, time);
      item.append(play);
      return item;
    }));
  }
}

function saveAudioPosition() {
  if (state && audio.readyState > 0) {
    lastPosition = Date.now();
    action({op: "playhead", time: playhead()}, true);
  }
}

audio.addEventListener("pause", saveAudioPosition);
audio.addEventListener("seeked", saveAudioPosition);
audio.addEventListener("error", () => message("audioError"));
audio.addEventListener("timeupdate", () => {
  if (replayEnd != null && audio.currentTime >= replayEnd) {
    replayEnd = null;
    audio.pause();
  }
  if (!audio.paused && Date.now() - lastPosition > 5000) saveAudioPosition();
  for (const word of byId("words").querySelectorAll("button")) {
    word.classList.toggle("active", Number(word.dataset.start) <= audio.currentTime && audio.currentTime < Number(word.dataset.end));
  }
});
byId("stamp").onclick = () => stamp("stamp");
byId("mark-end").onclick = () => stamp("end");
byId("back").onclick = () => { if (state) { replayEnd = null; seek(audio.currentTime - 5); } };
byId("forward").onclick = () => { if (state) { replayEnd = null; seek(audio.currentTime + 5); } };
byId("undo").onclick = () => action({op: "undo"});
byId("clear").onclick = () => action({op: "clear"});
byId("replay").onclick = () => replay();
byId("retry").onclick = () => action({op: "retry"});
byId("language").onclick = () => { lang = lang === "he" ? "en" : "he"; translate(); };
byId("correction").onsubmit = event => {
  event.preventDefault();
  action({op: "set", start: byId("start").valueAsNumber, end: byId("end").valueAsNumber});
};
document.addEventListener("keydown", event => {
  if (!state || event.repeat || /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) return;
  if (event.code === "Space" && !event.altKey && !event.ctrlKey && !event.metaKey) {
    event.preventDefault(); stamp("stamp");
  } else if ((event.ctrlKey || event.metaKey) && event.code === "KeyZ") {
    event.preventDefault(); action({op: "undo"});
  } else if (!event.altKey && !event.ctrlKey && !event.metaKey && ["KeyE", "KeyR"].includes(event.code)) {
    event.preventDefault();
    if (event.code === "KeyE") stamp("end"); else replay();
  }
});

translate();
getState().then(data => {
  state = data;
  render();
  if (state.playhead) {
    if (audio.readyState) seek(state.playhead);
    else audio.addEventListener("loadedmetadata", () => seek(state.playhead), {once: true});
  }
}).catch(() => message("closed"));
setInterval(async () => {
  if (!state || pending) return;
  const version = revision;
  try {
    const data = await getState();
    if (version === revision && !pending) { state = data; render(); }
  } catch {
    message("closed");
  }
}, 1200);
