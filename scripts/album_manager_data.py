"""Local catalog drafts and release operations. The static build never imports this module."""

from copy import deepcopy
from hashlib import sha256
from html import escape
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4
from xml.etree import ElementTree

from .import_album import add_word_estimates, cached_reference, duration, verified


def load_json(path):
    """Read a UTF-8 catalog or draft."""
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    """Replace complete documents atomically, including persistent local drafts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    temporary.replace(path)


def static_svg(data):
    """Allow self-contained vector shapes, gradients and text without active SVG features."""
    namespace = "{http://www.w3.org/2000/svg}"
    tags = {"svg", "title", "desc", "defs", "g", "path", "rect", "circle", "ellipse", "line",
            "polygon", "polyline", "text", "tspan", "linearGradient", "radialGradient", "stop"}
    attributes = {"viewBox", "role", "aria-labelledby", "id", "width", "height", "x", "y", "x1", "x2",
                  "y1", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "d", "points", "transform",
                  "fill", "fill-opacity", "opacity", "stroke", "stroke-width", "stroke-linecap",
                  "stroke-linejoin", "stroke-opacity", "stop-color", "stop-opacity", "offset",
                  "gradientTransform", "gradientUnits", "font-family", "font-size", "font-weight",
                  "letter-spacing", "direction", "text-anchor"}
    if len(data) > 500_000:
        return False
    try:
        text = data.decode("utf-8-sig")
        if "<!" in text or "<?" in text:
            return False
        root = ElementTree.fromstring(text)
    except (UnicodeError, ElementTree.ParseError):
        return False
    return root.tag == namespace + "svg" and all(
        node.tag in {namespace + tag for tag in tags}
        and all(key in attributes and "\\" not in value and
                ("url" not in value.lower() or re.fullmatch(r"url\(#[\w-]+\)", value))
                for key, value in node.attrib.items())
        for node in root.iter()
    )


def lyric_rows(path, title):
    """Read plain lines, Markdown song sections, correction JSON or timed TSV."""
    if path.suffix.lower() == ".json":
        data = load_json(path)
        if "lines" in data:
            return data["lines"]
        if title not in data or not isinstance(data[title], str):
            raise ValueError("JSON lyrics do not contain this exact song title.")
        return [[None, None, line] for line in data[title].splitlines() if line.strip()]
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() != ".md":
        return parse_cues(text)
    sections = {}
    selected = None
    plain = []
    for raw in text.splitlines():
        line = raw.removesuffix("\\")
        heading = line.rstrip(":").lstrip("# ").strip().casefold()
        if raw.startswith(("# ", "## ", "### ")) or raw.endswith(":"):
            selected = sections.setdefault(heading, [])
        elif line.strip():
            (selected if selected is not None else plain).append(line)
    if title.casefold() in sections:
        lines = sections[title.casefold()]
    elif len(sections) > 1:
        raise ValueError("This file contains multiple song headings. Set the matching song title first.")
    else:
        lines = plain + (next(iter(sections.values())) if sections else [])
    return parse_cues("\n".join(lines))


def parse_cues(text):
    """Convert TAB-separated start, end and text to editable rows."""
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split("\t", 2)
        if len(fields) != 3:
            rows.append([None, None, line])
            continue
        start, end, lyric = fields
        rows.append([float(start) if start.strip() else None, float(end) if end.strip() else None, lyric])
    return rows


def validate_cues(rows, seconds, vocal_only=()):
    """A cue uses the backing clock. Require increasing, non-overlapping times."""
    previous = 0
    for index, (start, end, text) in enumerate(rows, 1):
        if (start is None or end is None or not math.isfinite(start) or not math.isfinite(end)
                or not previous <= start <= end <= seconds or not text.strip()
                or (start == end and index - 1 not in vocal_only)):
            raise ValueError(f"Cue {index} needs text and non-overlapping start/end seconds within the backing track.")
        previous = end


def validate_words(words, cues, duration):
    """Validate sparse word times and optional manually reviewed phoneme anchors."""
    if not isinstance(words, dict):
        raise ValueError("Word timings must be an object keyed by zero-based cue number.")
    for cue, row in words.items():
        if not isinstance(cue, str) or not cue.isascii() or not cue.isdecimal() or str(int(cue)) != cue or not 0 <= int(cue) < len(cues) or not isinstance(row, list):
            raise ValueError(f"Invalid word timing cue {cue}.")
        count = len(cues[int(cue)][2].split())
        prev_index, prev_end = -1, 0
        for word in row:
            if not isinstance(word, list) or len(word) not in (3, 4):
                raise ValueError(f"Use [word, start, end, optional anchors] in cue {cue}.")
            index, start, end = word[:3]
            if (type(index) is not int or not prev_index < index < count
                    or not isinstance(start, (float, int)) or not isinstance(end, (float, int))
                    or not prev_end <= start < end <= duration):
                raise ValueError(f"Invalid or overlapping word boundary in cue {cue}.")
            prev_index, prev_end = index, end
            if len(word) == 4:
                if not isinstance(word[3], list):
                    raise ValueError(f"Use a list of [seconds, fraction] anchors in cue {cue}.")
                previous = (start, 0)
                for anchor in word[3]:
                    if (not isinstance(anchor, list) or len(anchor) != 2
                            or not all(isinstance(value, (float, int)) for value in anchor)
                            or not previous[0] < anchor[0] < end or not previous[1] < anchor[1] < 1):
                        raise ValueError(f"Invalid phoneme anchor in cue {cue}.")
                    previous = anchor


def validate_estimates(metadata, cues, words, duration):
    """Allow overlapping singers, but only one backing interval per display slot."""
    for cue, row in metadata.get("estimatedWords", {}).items():
        occupied = {w[0] for w in words.get(cue, [])}
        for span in row:
            validate_words({cue: [span]}, cues, duration)
            if span[0] in occupied:
                raise ValueError(f"Duplicate word timing in cue {cue}. / תזמון מילה כפול בשורה {cue}.")
            occupied.add(span[0])


def git(*args):
    """Use the repository's configured Git authentication and never print credentials."""
    result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"Git {args[0]} failed. Check the repository and authentication in your terminal.")
    return result.stdout.strip()


class CatalogDraft:
    """Manage staged audio, references and edits without touching tracked files."""

    def __init__(self, folder=Path(".cache/album-manager"), public=Path("public")):
        self.folder = folder
        self.public = public
        self.file = folder / "draft.json"
        self.baseline = [load_json(public / name) for name in ("albums.json", "catalog.json")]
        self.word_drafts = {}
        if self.file.exists():
            draft = load_json(self.file)
            if draft["baseline"] != self.baseline:
                raise ValueError(f"The published catalog changed since this draft began. Back up {self.file} before starting a new draft.")
            self.albums, self.songs, self.cues = draft["albums"], draft["songs"], draft["cues"]
            self.word_drafts = draft.get("word_drafts", {})
        else:
            self.albums, self.songs = deepcopy(self.baseline)
            self.cues = {}

    def persist(self):
        """Keep draft edits and an optimistic lock against external catalog changes."""
        write_json(self.file, dict(baseline=self.baseline, albums=self.albums, songs=self.songs, cues=self.cues, word_drafts=self.word_drafts))

    def path(self, url, *, staged=False):
        """Resolve only catalog-owned file namespaces inside the staging or public tree."""
        match = re.fullmatch(r"/(songs|albums)/[a-zA-Z0-9_-]+\.[a-zA-Z0-9]+", url)
        if not match:
            raise ValueError(f"Unsupported catalog asset path: {url}")
        relative = url[1:]
        candidate = self.folder / relative
        return candidate if staged or candidate.is_file() else self.public / relative

    @staticmethod
    def new_id():
        """Allocate a persistent ID independent of display title and album."""
        return uuid4().hex[:16]

    def import_asset(self, path, *, artwork=False):
        """Stage a content-addressed asset. Original source files stay untouched."""
        if path.stat().st_size > 100_000_000:
            raise ValueError("Files larger than 100 MB cannot be published through ordinary Git.")
        ext = path.suffix.lower()
        allowed = (".png", ".jpg", ".jpeg", ".webp", ".svg") if artwork else (".mp3", ".wav", ".flac", ".ogg")
        if ext not in allowed:
            raise ValueError("Choose a supported image or audio file.")
        data = path.read_bytes()
        if artwork:
            valid = static_svg(data) if ext == ".svg" else (
                data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or data[:4] == b"RIFF" and data[8:12] == b"WEBP")
            if not valid:
                raise ValueError("Choose a valid PNG, JPEG, WebP or static SVG. / יש לבחור תמונה תקינה או SVG סטטי.")
        seconds = None if artwork else duration(data)
        key = sha256(data).hexdigest()[:16]
        url = f"/{'albums' if artwork else 'songs'}/{key}{ext}"
        target = self.path(url, staged=True)
        if not self.path(url).exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(uuid4().hex + ".tmp")
            temporary.write_bytes(data)
            temporary.replace(target)
        elif self.path(url).read_bytes() != data:
            raise ValueError("Media digest conflict. Check staged assets.")
        if artwork:
            return url
        if not seconds:
            raise ValueError("The audio file contains no samples.")
        return {"name": path.name, "url": url, "duration": seconds}

    def lyrics(self, song):
        """Draft edits take precedence over the currently published cue list."""
        if song["id"] in self.cues:
            return deepcopy(self.cues[song["id"]])
        return load_json(self.path(song["ref"]))["lines"] if song.get("ref") else []

    def word_timings(self, song):
        """Expose only timings tied to the exact current cue text and bounds."""
        cues = self.lyrics(song)
        draft = self.word_drafts.get(song["id"])
        reference = draft if draft is not None else load_json(self.path(song["ref"])) if song.get("ref") else {}
        published = {
            tuple(cue): timings
            for i, cue in enumerate(reference.get("lines", []))
            if (timings := reference.get("words", {}).get(str(i)))
        }
        return {str(i): published[tuple(cue)] for i, cue in enumerate(cues) if tuple(cue) in published}

    def timing_metadata(self, song, cues, words):
        """Carry closed rows and edge timings only across exact cue matches."""
        source = self.word_drafts.get(song["id"])
        if source is None:
            path = self.path(song["ref"]) if song.get("ref") else None
            source = load_json(path) if path and path.is_file() else {}
        indices = {tuple(source["lines"][i]): str(i) for i in source.get("vocalOnly", [])}
        extra = {}
        for i, cue in enumerate(cues):
            key = indices.get(tuple(cue))
            if key is None:
                continue
            extra.setdefault("vocalOnly", []).append(i)
            fixed = {entry[0] for entry in words.get(str(i), [])}
            for field in ("estimatedWords", "previewWords"):
                spans = [span for span in source.get(field, {}).get(key, [])
                         if field == "previewWords" or span[0] not in fixed]
                if spans:
                    extra.setdefault(field, {})[str(i)] = deepcopy(spans)
        return extra

    def auto_sync(self, song):
        """Replace timings in the saved draft using only text and verified audio."""
        from .auto_lyrics import AutomaticLyrics
        from .lyric_sync import sync_source
        if not song.get("ref") or not song.get("back") or not song.get("original") or song.get("listenOnly"):
            raise ValueError("Generate a verified pair first. / יש לאמת את זוג ההקלטות תחילה.")
        ref = load_json(self.path(song["ref"]))
        if not verified(ref["checks"]) or song.get("offset") != ref["offset"]:
            raise ValueError("Verify audio alignment. / יש לאמת את סנכרון ההקלטות.")
        if not hasattr(self, "automatic"):
            self.automatic = AutomaticLyrics()
        current, source = self.lyrics(song), sync_source(song)
        duration = song["back"]["duration"]
        lines = [row[2] for row in current]
        result = self.automatic.align(self.path(source["original"]), self.path(source["back"]),
                                      source["offset"], duration, lines)
        if (current != self.lyrics(song) or source != sync_source(song)
                or lines != [row[2] for row in result["lines"]]):
            raise ValueError("Song changed during alignment. / השיר השתנה במהלך הסנכרון.")
        validate_cues(result["lines"], duration, result["vocalOnly"])
        validate_words(result["words"], result["lines"], duration)
        validate_estimates(result, result["lines"], result["words"], duration)
        self.cues[song["id"]] = result["lines"]
        self.word_drafts[song["id"]] = deepcopy(result)
        self.persist()
        return result

    def save_word_timings(self, song, words):
        """Save estimated or reviewed word timings for the current draft cues."""
        if not song.get("ref") or not song.get("back"):
            raise ValueError("Generate the audio reference first.")
        cues = self.lyrics(song)
        validate_cues(cues, song["back"]["duration"], self.timing_metadata(song, cues, {}).get("vocalOnly", []))
        validate_words(words, cues, song["back"]["duration"])
        self.cues[song["id"]] = cues
        self.word_drafts[song["id"]] = {"lines": deepcopy(cues), "words": words, **self.timing_metadata(song, cues, words)}
        self.persist()

    def align_words(self, song):
        """Run the same offline alignment as the release tool on the draft audio."""
        from .align_words import WordAligner
        cues = self.lyrics(song)
        if not cues or not song.get("ref"):
            raise ValueError("Save timed line cues and generate the audio reference first.")
        validate_cues(cues, song["back"]["duration"], self.timing_metadata(song, cues, {}).get("vocalOnly", []))
        if not hasattr(self, "aligner"):
            self.aligner = WordAligner(os.environ.get("INVARBEAT_ALIGN_DEVICE", "cpu"))
        existing = self.word_timings(song)
        words = self.aligner.align(
            self.path(song["original"]["url"]), self.path(song["back"]["url"]),
            {"offset": song["offset"], "lines": cues, "words": existing},
            fill_gaps=bool(existing),
        )
        self.save_word_timings(song, words)
        return sum(map(len, words.values()))

    def apply_automatic_lyrics(self, song, proposal):
        """Merge legacy proposals without inventing timestamps in unmatched gaps."""
        if not song.get("ref") or not song.get("back") or song.get("listenOnly"):
            raise ValueError("A verified playable audio pair is required.")
        current = self.lyrics(song)
        proposed = proposal["lines"]
        if [r[2] for r in current] != [r[2] for r in proposed]:
            raise ValueError("Proposal lyrics do not match the draft.")
        duration = song["back"]["duration"]
        rows = deepcopy(current)
        for i, row in enumerate(rows):
            if row[0] is None and proposed[i][0] is not None:
                a, b = proposed[i][:2]
                prior = max((r[1] for r in rows[:i] if r[1] is not None), default=0)
                following = min((r[0] for r in current[i + 1:] if r[0] is not None), default=duration)
                if prior <= a < b <= following:
                    row[:2] = [a, b]
        validate_cues([r for r in rows if r[0] is not None and r[1] is not None and r[0] != r[1]], duration)
        existing = self.word_timings(song)
        words = {k: deepcopy(v) for k, v in proposal.get("words", {}).items()
                 if rows[int(k)] == proposed[int(k)]}
        for i, row in enumerate(current):
            if row != rows[i]:
                existing.pop(str(i), None)
        words.update(existing)
        validate_words(words, rows, duration)
        self.cues[song["id"]] = rows
        self.word_drafts[song["id"]] = {"lines": deepcopy(rows), "words": words, **self.timing_metadata(song, rows, words)}
        self.persist()
        return rows

    def align_untimed(self, song):
        """Stage offline line and word proposals, retaining uncertain and unmatched lines."""
        from .align_lines import align_lyrics
        from .lyric_sync import sync_source
        if not song.get("original"):
            raise ValueError("An original recording is required.")
        cues = self.lyrics(song)
        if not cues:
            raise ValueError("Import lyrics first.")
        if not hasattr(self, "aligner"):
            from .align_words import WordAligner
            self.aligner = WordAligner(os.environ.get("INVARBEAT_ALIGN_DEVICE", "cpu"))
        original = self.path(song["original"]["url"])
        backing = self.path(song["back"]["url"]) if song.get("back") else None
        offset = song.get("offset") if song.get("ref") else None
        ctc_path = os.environ.get("INVARBEAT_HEBREW_CTC_PATH")
        hebrew_path = os.environ.get("INVARBEAT_HEBREW_WHISPER_PATH")
        text = " ".join(cue[2] for cue in cues)
        if len(re.findall(r"[\u05d0-\u05ea]", text)) > len(re.findall("[A-Za-z]", text)) and backing and offset is not None:
            if bool(ctc_path) != bool(hebrew_path):
                raise ValueError("Set both INVARBEAT_HEBREW_CTC_PATH and INVARBEAT_HEBREW_WHISPER_PATH.")
            if ctc_path and hebrew_path:
                from .align_ctc import HebrewLyricAligner
                if not hasattr(self, "hebrew_aligner"):
                    self.hebrew_aligner = HebrewLyricAligner(
                        ctc_path, hebrew_path, self.aligner.model, os.environ.get("INVARBEAT_ALIGN_DEVICE", "cpu"))
                result = self.hebrew_aligner.propose(original, backing, offset, cues,
                                                    retained_words=self.word_timings(song))
                result["source"] = sync_source(song)
                report = self.folder / "reviews" / (song["id"] + ".ctc-gaps.json")
                write_json(report, result)
                self.apply_automatic_lyrics(song, result)
                return result
        existing = self.word_timings(song)
        result = align_lyrics(self.aligner, original, backing, offset, cues)
        result["source"] = sync_source(song)
        # Preserve existing timings while merging the proposal.
        # Otherwise the preview would incorrectly present them as trusted anchors.
        retained = {str(i): existing[str(i)] for i, line in enumerate(cues)
                    if str(i) in existing and line == result["lines"][i]}
        report = self.folder / "reviews" / (song["id"] + ".json")
        write_json(report, result)
        self.persist()
        if offset is not None and not song.get("listenOnly"):
            self.apply_automatic_lyrics(song, result)
        return result

    def change_audio(self, song, role, track):
        """A changed source pair invalidates its old alignment and pitch reference."""
        old = song.get(role, {})
        if old.get("url") == (track or {}).get("url"):
            if track:
                song[role] = track
            return
        self.cues[song["id"]] = self.lyrics(song)
        self.word_drafts.pop(song["id"], None)
        song.pop("ref", None)
        song.pop("offset", None)
        if track:
            song[role] = track
        else:
            song.pop(role, None)

    def complete_words(self, song, reference):
        """Attach fresh display estimates wherever edited or newly imported cues have gaps."""
        if song.get("ref"):
            for key in ("vocalOnly", "estimatedWords", "previewWords"):
                reference.pop(key, None)
            reference.update(self.timing_metadata(song, reference["lines"], reference.get("words", {})))
            add_word_estimates(
                reference, self.path(song["original"]["url"]), self.path(song["back"]["url"]),
                song["back"]["duration"],
            )
        return reference

    def generate(self, song):
        """Reuse cached pairing, pitch extraction and pitch review. Keep hand-timed lyrics."""
        if not song.get("original") or not song.get("back"):
            raise ValueError("Both audio versions are required.")
        words = self.word_timings(song)
        self.cues[song["id"]] = self.lyrics(song)
        reference = cached_reference(
            self.path(song["original"]["url"]),
            self.path(song["back"]["url"]), transcribe=False,
        )
        if not reference:
            raise ValueError("The audio versions did not yield a verified alignment and melody. This song can stay listen-only.")
        song["offset"] = reference["offset"]
        song["ref"] = f"/songs/{song['id']}.json"
        song.pop("listenOnly", None)
        reference["lines"] = self.cues[song["id"]]
        if words:
            reference["words"] = words
        write_json(self.path(song["ref"], staged=True), self.complete_words(song, reference))
        self.persist()

    def validate(self):
        """Check IDs, links, media, lyrics and the verified backing-time contract."""
        for row in [*self.albums, *self.songs, *self.baseline[1]]:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", row["id"]):
                raise ValueError("Invalid album or song ID.")
        albums = {album["id"] for album in self.albums}
        if len(albums) != len(self.albums) or len({s["id"] for s in self.songs}) != len(self.songs):
            raise ValueError("Album and song IDs must be unique.")
        for album in self.albums:
            if not album["title"].strip():
                raise ValueError("An album is missing its title.")
            if album.get("artwork") and not self.path(album["artwork"]).is_file():
                raise ValueError(f"Missing artwork for {album['title']}.")
        for song in self.songs:
            title = song["title"].strip()
            tracks = [song[k] for k in ("original", "back") if song.get(k)]
            if not title or not song["artist"].strip() or not tracks:
                raise ValueError("Each song needs a title, artist credit and at least one audio file.")
            if song.get("albumId") and song["albumId"] not in albums:
                raise ValueError(f"{title} refers to an unknown album.")
            if any(not self.path(track["url"]).is_file() for track in tracks):
                raise ValueError(f"Missing audio for {title}.")
            cues = self.lyrics(song)
            if song.get("listenOnly") and (song.get("ref") or song.get("offset") is not None):
                raise ValueError(f"{title} is designated listen-only and must have no karaoke reference or offset.")
            if cues and not song.get("ref") and not song.get("listenOnly"):
                raise ValueError(f"Generate a reference for {title} to publish its lyrics.")
            if song.get("ref"):
                ref = load_json(self.path(song["ref"]))
                back = song["back"]["duration"]
                if (len(tracks) != 2 or not verified(ref["checks"])
                        or ref["offset"] != song.get("offset")
                        or abs(len(ref["pitch"]) * .04 - back) > .05):
                    raise ValueError(f"Invalid karaoke reference for {title}. Generate it again.")
                words = self.word_timings(song)
                metadata = self.timing_metadata(song, cues, words)
                try:
                    validate_cues(cues, back, metadata.get("vocalOnly", []))
                    validate_words(words, cues, back)
                    validate_estimates(metadata, cues, words, back)
                except ValueError as exc:
                    raise ValueError(f"{title} · {exc}") from exc

    def preview(self, song):
        """Build a local browser preview with both original and backing clocks."""
        if not song.get("original") and not song.get("back"):
            raise ValueError("Import an audio file first.")
        cues = self.lyrics(song)
        title = escape(song["title"])
        players = []
        for role, label in (("original", "Original"), ("back", "Instrumental")):
            if track := song.get(role):
                url = self.path(track["url"]).resolve().as_uri()
                players.append(f'<p>{label} <audio id="{role}" controls preload="none" src="{url}"></audio></p>')
        cue_data = json.dumps(cues, ensure_ascii=False).replace("<", "\\u003c")
        offset = float(song.get("offset", 0))
        words = self.word_timings(song)
        preview_ref = self.complete_words(song, {"offset": offset, "lines": cues, "words": words})
        words_data = json.dumps(words)
        estimates_data = json.dumps(preview_ref.get("estimatedWords", {}))
        preview = self.folder / "preview.html"
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8">
<title>{title} · InvarBeat preview</title><h1 dir="auto">{title}</h1>
{''.join(players)}<p id="lyric" dir="auto"></p><ol id="cues"></ol>
<script>
const cues = {cue_data};
const words = {words_data};
const estimates = {estimates_data};
const edges = {json.dumps(preview_ref.get("previewWords", {}))};
const line = document.getElementById("lyric");
const players = [...document.querySelectorAll("audio")];
let audio = document.getElementById("back") || players[0];
const offset = {offset};
const shift = player => player.id === "original" ? offset : 0;
const rows = cues.map(([a,b,text], i) => {{
  const row = document.createElement("span");
  row.dir = "auto";
  row.style.display = "block";
  const nodes = [];
  for (const part of text.split(/(\\s+)/)) {{
    if (!part || /^\\s+$/.test(part)) {{ row.append(part); continue; }}
    const node = document.createElement("bdi");
    node.textContent = part;
    nodes.push(node);
    row.append(node);
  }}
  const windows = {{}};
  for (const player of players) {{
    const spans = new Map();
    for (const [slot,start,end] of estimates[i] || []) spans.set(slot, [start,end,true]);
    for (const [slot,start,end] of words[i] || []) spans.set(slot, [start,end,false]);
    if (player.id === "original") {{
      for (const [slot,start,end] of edges[i] || []) spans.set(slot, [start,end,true]);
    }}
    const values = [...spans.values()];
    const start = values.length ? Math.min(...values.map(v => v[0])) : a;
    const end = values.length ? Math.max(...values.map(v => v[1])) : b;
    windows[player.id] = {{ start, end, spans }};
  }}
  if (a !== null && b !== null) {{
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.dir = "auto";
    button.textContent = windows[audio.id].start.toFixed(2) + " · " + text;
    button.onclick = () => {{ audio.currentTime = Math.max(0, windows[audio.id].start+shift(audio)); }};
    item.append(button);
    document.getElementById("cues").append(item);
  }}
  return {{ row, nodes, windows }};
}});
function display() {{
  const time = audio.currentTime-shift(audio);
  let position = 0;
  for (const {{row,nodes,windows}} of rows) {{
    const {{start,end,spans}} = windows[audio.id];
    if (start === null || end === null || time < start || time >= end) {{
      if (row.parentNode) row.remove();
      continue;
    }}
    if (line.children[position] !== row) line.insertBefore(row, line.children[position] || null);
    position++;
    nodes.forEach((node, slot) => {{
      const span = spans.get(slot);
      node.style.color = span && time >= span[0] ? "#7e22ce" : "";
      node.title = span?.[2] ? "Estimated timing / תזמון משוער" : "";
      node.style.textDecoration = span?.[2] ? "underline dashed" : "";
    }});
  }}
}}
for (const player of players) {{
  player.onplay = player.onseeking = () => {{
    audio = player;
    for (const other of players) if (other !== player) other.pause();
    display();
  }};
  player.ontimeupdate = player.onpause = display;
}}
function tick() {{
  if (!audio.paused) display();
  requestAnimationFrame(tick);
}}
display();
tick();
</script></html>''', encoding="utf8")
        return preview

    def preview_album(self, album):
        """Preview the saved album credit, optional cover, and assigned tracks locally."""
        title, artist = escape(album["title"]), escape(album["artist"])
        cover = ""
        if album.get("artwork"):
            url = self.path(album["artwork"]).resolve().as_uri()
            cover = f'<img width="240" src="{url}" alt="Album artwork">'
        tracks = "".join(
            f'<li dir="auto">{escape(song["title"])} · {escape(song["artist"])}</li>'
            for song in self.songs if song.get("albumId") == album["id"]
        )
        preview = self.folder / "album-preview.html"
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_text(
            f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>'
            f'<h1 dir="auto">{title}</h1><p dir="auto">{artist}</p>{cover}<ol>{tracks}</ol></html>',
            encoding="utf8",
        )
        return preview

    @staticmethod
    def assets(albums, songs):
        """List exactly the assets these collections reference, deduplicated by URL."""
        return {a["artwork"] for a in albums if a.get("artwork")} | {
            url for song in songs for url in (
                song.get("ref"), song.get("original", {}).get("url"), song.get("back", {}).get("url"),
            ) if url
        }

    def release_files(self, version, date, note):
        """Assemble the catalog and referenced changes. Old unshared files are removed."""
        self.validate()
        put = {
            self.public / "catalog.json": self.songs,
            self.public / "albums.json": self.albums,
            self.public / "version.json": {"version": version, "releaseDate": date, "changelog": [note]},
        }
        current = self.assets(self.albums, self.songs)
        previous = self.assets(*self.baseline)
        remove = set()
        for url in previous - current:
            self.path(url, staged=True)  # Enforce the catalog path allowlist before deletion.
            remove.add(self.public / url[1:])
        for url in current:
            source = self.path(url)
            target = self.public / url[1:]
            if source != target:
                put[target] = source
        for song in self.songs:
            if song.get("ref") and song["id"] in self.cues:
                ref_file = self.public / song["ref"][1:]
                reference = load_json(self.path(song["ref"]))
                words = self.word_timings(song)
                reference["lines"] = self.cues[song["id"]]
                reference.pop("words", None)
                if words:
                    reference["words"] = words
                put[ref_file] = self.complete_words(song, reference)
                correction = Path("corrections") / (song["id"] + ".json")
                data = load_json(correction) if correction.exists() else {}
                for field in ("words", "vocalOnly", "estimatedWords", "previewWords"):
                    data.pop(field, None)
                put[correction] = {**data, "lines": reference["lines"], **({"words": words} if words else {}),
                                   **self.timing_metadata(song, reference["lines"], words)}
        for song in self.baseline[1]:
            if song.get("ref") in previous - current:
                remove.add(Path("corrections") / (song["id"] + ".json"))
        return put, remove

    def publish(self, version, date, note, *, include_staged=False):
        """Publish the draft and optionally approved index changes in a single commit."""
        if self.baseline != [load_json(self.public / name) for name in ("albums.json", "catalog.json")]:
            raise ValueError("The checkout's catalog changed. Reopen the draft before publishing.")
        if (git("branch", "--show-current") != "main" or git("diff", "--name-only")
                or git("ls-files", "--others", "--exclude-standard")):
            raise ValueError("Publish from main with all release changes staged and the working tree clean.")
        if git("diff", "--cached", "--name-only") and not include_staged:
            raise ValueError("Confirm that the staged changes are part of the release.")
        git("fetch", "origin", "main")
        if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
            raise ValueError("Local main and origin/main must match before publishing.")
        put, remove = self.release_files(version, date, note)
        for file in (Path("package.json"), Path("package-lock.json")):
            data = load_json(file)
            data["version"] = version
            if "" in data.get("packages", {}):
                data["packages"][""]["version"] = version
            put[file] = data
        changelog = Path("CHANGELOG.md")
        text = changelog.read_text(encoding="utf8")
        put[changelog] = text.replace("# Changelog", f"# Changelog\n\n## {version} — {date}\n\n- {note}", 1).encode()
        touched = sorted(set(put) | {path for path in remove if path.is_file()})
        index = git("write-tree")
        # The initial worktree check lets a failed build restore the exact release paths and index.
        snapshots = {path: path.read_bytes() if path.is_file() else None for path in touched}
        try:
            for path, data in put.items():
                if isinstance(data, Path):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(data, path)
                elif isinstance(data, bytes):
                    path.write_bytes(data)
                else:
                    write_json(path, data)
            for path in remove:
                path.unlink(missing_ok=True)
            npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
            if npm is None:
                raise RuntimeError("npm is required for the production build.")
            if subprocess.run([npm, "run", "build"]).returncode:
                raise RuntimeError("Production build failed. See launcher output. The local release was rolled back.")
            git("add", "-A", "--", *(str(path) for path in touched))
            git("commit", "-m", f"Publish InvarBeat catalog v{version}")
        except Exception:
            git("read-tree", index)
            for path, before in snapshots.items():
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(before)
            raise
        for url in self.assets(self.albums, self.songs):
            self.path(url, staged=True).unlink(missing_ok=True)
        self.baseline = deepcopy([self.albums, self.songs])
        self.cues = {s["id"]: self.cues[s["id"]] for s in self.songs
                     if s.get("listenOnly") and s["id"] in self.cues}
        self.word_drafts = {}
        self.persist()
        try:
            git("push", "origin", "main")
        except RuntimeError as exc:
            raise RuntimeError("The local release was committed, but the push failed. Resolve Git in your terminal and run git push origin main.") from exc
        return git("rev-parse", "--short", "HEAD")
