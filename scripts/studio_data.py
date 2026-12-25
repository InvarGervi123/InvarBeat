"""Local Studio transactions. Only the head pointer changes when saving or undoing."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
from uuid import uuid4
from zipfile import ZipFile

from .album_manager_data import CatalogDraft, load_json, write_json, parse_cues
from .import_album import cached_reference, normalize

ROOT = Path(".cache/studio")
SCHEMA = load_json(Path(__file__).resolve().parents[1] / "src/site-schema.json")
AUDIO = {".mp3", ".wav", ".ogg", ".flac"}
ART = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
MARKER = re.compile(r"קריוקי|פלייבק|(?<![^\W_])(?:instrumental|karaoke)(?![^\W_])", re.I)


def checked(config, songs, exists):
    """Migrate the flat v0 format, then validate types, ranges, asset paths and scopes."""
    if not isinstance(config, dict):
        raise ValueError("Expected site settings JSON.")
    if config.get("version") == 0:
        config = dict(version=1, values={k: v for k, v in config.items() if k != "version"}, songs={})
    if (set(config) != {"version", "values", "songs"} or type(config["version"]) is not int
            or config["version"] != 1 or not isinstance(config["songs"], dict)
            or not config["songs"].keys() <= {s["id"] for s in songs}):
        raise ValueError("Unknown site format or missing song. Import version 1.")
    for song, values in [(None, config["values"]), *config["songs"].items()]:
        if not isinstance(values, dict):
            raise ValueError("Expected a settings object.")
        for key, value in values.items():
            f = SCHEMA.get(key)
            if (not f or song and not f.get("song") or type(value) is not type(f["default"])
                    or "min" in f and not f["min"] <= value <= f["max"]
                    or "options" in f and value not in f["options"]
                    or f["kind"] == "text" and (not value.strip() or len(value) > (24 if key == "brand" else 120))
                    or f["kind"] == "color" and not re.fullmatch("#[a-fA-F0-9]{6}", value)
                    or f["kind"] == "asset" and value != f["default"] and not (
                        re.fullmatch(r"/albums/[a-f0-9]{16}\.(svg|png|webp|jpe?g)", value) and exists(value))):
                raise ValueError(f"Invalid setting / הגדרה לא תקינה · {key}")
    return config


def unpack(files, spool):
    """Bound expanded uploads and discard all archive paths before touching disk."""
    remaining = 512_000_000
    count = 0
    for name, path in files:
        if Path(name).suffix.lower() != ".zip":
            remaining -= path.stat().st_size
            if remaining < 0:
                raise ValueError("Split this batch into smaller imports.")
            yield name, path
            continue
        with ZipFile(path) as archive:
            for member in archive.infolist():
                name = Path(member.filename.replace("\\", "/")).name
                ext = Path(name).suffix.lower()
                if name.startswith(".") or ext not in AUDIO | ART | {".txt", ".tsv"}:
                    continue
                remaining -= member.file_size
                count += 1
                if remaining < 0 or member.file_size > 100_000_000 or count > 500:
                    raise ValueError("Split large ZIPs. Limit 500 files, 512 MB expanded, 100 MB each.")
                target = spool / (uuid4().hex + ext)
                target.write_bytes(archive.read(member))
                yield name, target


def quality(ref, minimum=3):
    """Report verified pair strength and unscored intervals, not inferred lyric accuracy."""
    pitch = ref["pitch"]
    gaps = []
    start = 0
    for i, note in enumerate([*pitch, 1]):
        if note:
            if (i - start) * .04 >= minimum:
                gaps.append([round(start * .04, 2), round(i * .04, 2)])
            start = i + 1
    return dict(coverage=round(100 * sum(map(bool, pitch)) / len(pitch), 1),
                weakest=min(v for _, v in ref["checks"]), gaps=gaps, offset=ref["offset"])


class Studio(CatalogDraft):
    """One isolated working revision per transaction. Media and generated refs are immutable."""

    fields = ("songs", "albums", "cues", "word_drafts", "config", "refs", "parked", "reports")

    def __init__(self, root=ROOT, public=Path("public")):
        super().__init__(root / "media", public)
        self.root = root
        self.pointer = root / "head.json"
        self.history = dict(undo=[], redo=[], revision="")
        self.config = load_json(public / "site.json")
        self.base_config = deepcopy(self.config)
        self.refs, self.parked, self.reports = {}, {}, {}
        self.base = sha256(json.dumps([self.baseline, self.config, load_json(public / "version.json")],
                                      sort_keys=True).encode()).hexdigest()
        if self.pointer.exists():
            self.history = load_json(self.pointer)
            if self.history["base"] != self.base:
                raise ValueError("Public release changed. Archive .cache/studio/head.json before starting a new draft.")
            self.load(self.history["revision"])

    def path(self, url, *, staged=False):
        """Resolve generated references by immutable digest across history changes."""
        path = super().path(url, staged=staged)
        return self.root / "refs" / self.refs[url] if url in self.refs else path

    def load(self, revision):
        """Load a complete private revision."""
        data = load_json(self.root / "history" / (revision + ".json"))
        for key in self.fields:
            setattr(self, key, data[key])

    def persist(self):
        """Atomically advance the head after all revision data is durable."""
        revision = uuid4().hex
        write_json(self.root / "history" / (revision + ".json"), {k: getattr(self, k) for k in self.fields})
        undo = self.history["undo"] + ([self.history["revision"]] if self.history["revision"] else [])
        self.history = dict(base=self.base, revision=revision, undo=undo[-60:], redo=[])
        write_json(self.pointer, self.history)

    def travel(self, direction):
        """Undo or redo without mutating snapshots."""
        other = {"undo": "redo", "redo": "undo"}[direction]
        self.history[other].append(self.history["revision"])
        self.history["revision"] = self.history[direction].pop()
        self.load(self.history["revision"])
        write_json(self.pointer, self.history)

    def song(self, sid):
        """Require a stable catalog ID, never a user-supplied filesystem path."""
        return next(s for s in self.songs if s["id"] == sid)

    def configure(self, config):
        """Validate the entire settings transaction, including imported artwork."""
        self.config = checked(config, self.songs, lambda u: self.path(u).is_file())

    @staticmethod
    def assets(albums, songs):
        """Include individual track covers and collection art."""
        return CatalogDraft.assets([*albums, *songs], songs)

    def lyrics(self, song):
        """Keep the private lyric editor populated for parked karaoke tracks."""
        return super().lyrics({**song, **self.parked.get(song["id"], {})})

    def mode(self, song, listen):
        """Park a playable reference so switching mode is reversible without inference."""
        sid = song["id"]
        if listen:
            if song.get("ref"):
                self.parked[sid] = {k: song.pop(k) for k in ("ref", "offset")}
            song["listenOnly"] = True
        else:
            song.pop("listenOnly", None)
            song.update(self.parked.pop(sid, {}))

    def text(self, song, text):
        """Keep exact matching cues and their word metadata when editing timed TSV."""
        rows = parse_cues(text)
        if any(v is not None and not math.isfinite(v) for row in rows for v in row[:2]):
            raise ValueError("Use finite seconds / יש להזין מספר שניות תקין")
        if rows != self.lyrics(song):
            self.cues[song["id"]] = rows

    def update(self, data):
        """Apply only editable metadata, lyric text and ordering, never client-supplied URLs."""
        kind = data["kind"]
        rows = {"album": self.albums, "song": self.songs}[kind]
        for sid in data["ids"]:
            if sid:
                row = next(s for s in rows if s["id"] == sid)
            else:
                row = dict(id=self.new_id(), artist="", title="")
                if kind == "song":
                    row["art"] = 0
                rows.append(row)
            if data.get("delete"):
                rows.remove(row)
                if kind == "album":
                    for song in self.songs:
                        if song.get("albumId") == sid:
                            song.pop("albumId")
                else:
                    for table in (self.cues, self.parked, self.word_drafts, self.reports, self.config["songs"]):
                        table.pop(sid, None)
                continue
            for key, value in data.get("changes", {}).items():
                if key in ("artist", "title") or kind == "song" and key in ("albumId", "category"):
                    if not isinstance(value, str) or len(value) > 500:
                        raise ValueError("Invalid metadata.")
                    if key in ("albumId", "category") and not value:
                        row.pop(key, None)
                    else:
                        row[key] = value
                elif kind == "song" and key in ("featured", "hidden", "listenOnly") and type(value) is bool:
                    if key == "listenOnly":
                        self.mode(row, value)
                    elif value:
                        row[key] = True
                    else:
                        row.pop(key, None)
                elif key == "clearArt":
                    row.pop("artwork", None)
                else:
                    raise ValueError("Invalid field.")
            if "move" in data:
                pos = max(0, min(len(rows)-1, rows.index(row) + int(data["move"])))
                rows.remove(row)
                rows.insert(pos, row)
        for sid, text in data.get("lyrics", {}).items():
            self.text(self.song(sid), text)

    def replace(self, song, role, track):
        """Invalidate timings when audio changes, retaining the lyric strings."""
        if song.get(role, {}).get("url") == track["url"]:
            return
        self.mode(song, False)
        self.change_audio(song, role, track)
        self.cues[song["id"]] = [[None, None, text] for _, _, text in self.lyrics(song)]
        self.reports.pop(song["id"], None)

    def ingest(self, files, album="", artist=""):
        """Pair one batch using v1.6 aliases, reject ambiguous roles and skip byte duplicates."""
        known = {Path(s[k]["url"]).stem for s in self.songs for k in ("back", "original") if s.get(k)}
        groups, lyrics, skipped = {}, {}, []
        collection = next((a for a in self.albums if a["id"] == album), None)
        if album and not collection:
            raise ValueError("Choose an album or singles.")
        for name, file in files:
            ext = file.suffix.lower()
            credit, _, stem = Path(name).stem.rpartition(" - ")
            title = MARKER.sub("", stem).strip(" -_()[]")
            key = normalize(title)
            if ext in ART and collection and not collection.get("artwork"):
                collection["artwork"] = self.import_asset(file, artwork=True)
            elif ext in (".txt", ".tsv"):
                if key in lyrics:
                    raise ValueError("Duplicate lyrics · " + name)
                lyrics[key] = file.read_text(encoding="utf-8-sig")
            elif ext in AUDIO:
                digest = sha256(file.read_bytes()).hexdigest()[:16]
                if digest in known:
                    skipped.append(name)
                    continue
                known.add(digest)
                role = "back" if MARKER.search(stem) else "original"
                group = groups.setdefault(key, {})
                if role in group or not key:
                    raise ValueError("Ambiguous title. Rename or split batch · " + name)
                group[role] = dict(self.import_asset(file), name=name)
                if role == "original" or "title" not in group:
                    group.update(title=title, artist=credit or artist or (collection or {}).get("artist", ""))
            else:
                skipped.append(name)
        ids = []
        for key, group in groups.items():
            song = dict(id=self.new_id(), art=0, **group)
            if album:
                song["albumId"] = album
            if not all(k in song for k in ("original", "back")):
                song["listenOnly"] = True
            self.songs.append(song)
            ids.append(song["id"])
            if key in lyrics:
                self.text(song, lyrics.pop(key))
        return ids, skipped + list(lyrics)

    def store_ref(self, url, reference):
        """Store a generated or restored reference without shadowing previous revisions."""
        key = sha256(json.dumps(reference).encode()).hexdigest() + ".json"
        write_json(self.root / "refs" / key, reference)
        self.refs[url] = key

    def process(self, song, preset="full", gap=3, force=False):
        """Reuse the reviewed guide, align only missing cues unless explicitly requested."""
        if song.get("listenOnly") or not song.get("original") or not song.get("back"):
            raise ValueError("Choose karaoke and supply both recordings.")
        if preset not in ("guide", "full", "strict") or not 1 <= gap <= 30:
            raise ValueError("Invalid processing options.")
        if not song.get("ref"):
            ref = cached_reference(*(self.path(song[k]["url"]) for k in ("original", "back")), transcribe=False)
            if not ref:
                raise ValueError("Alignment or melody rejected. Check pairing or select listen-only.")
            song.update(offset=ref["offset"], ref=f"/songs/{song['id']}.json")
            self.store_ref(song["ref"], ref)
        ref = load_json(self.path(song["ref"]))
        report = quality(ref, gap)
        self.reports[song["id"]] = report
        self.persist()
        if preset == "strict" and (report["weakest"] < .3 or report["coverage"] < 5):
            raise ValueError("Strict review flagged a weak guide. Listen before approving.")
        cues = self.lyrics(song)
        if preset != "guide" and cues and (force or any(a is None or b is None for a, b, _ in cues)):
            if not force and any(a is not None or b is not None for a, b, _ in cues):
                raise ValueError("Mixed timing. Review or confirm Replace timings. / בדקו או אשרו החלפת תזמונים.")
            self.auto_sync(song)

    def validate(self):
        """Check config, media integrity and all legacy publication requirements."""
        self.configure(self.config)
        super().validate()
        for song in self.songs:
            if not song.get("ref") and not song.get("listenOnly") and song.get("back") and song.get("original"):
                raise ValueError(song["title"] + " · Process or choose listen-only. / יש לעבד או לבחור בהאזנה בלבד.")
            if song.get("artwork") and not self.path(song["artwork"]).is_file():
                raise ValueError("Missing cover · " + song["title"])
            for role in ("original", "back"):
                if track := song.get(role):
                    path = self.path(track["url"])
                    if path.stem != sha256(path.read_bytes()).hexdigest()[:16]:
                        raise ValueError("Audio digest mismatch · " + track["name"])

    def assets_used(self):
        """Include private parked guides and configured identity assets in backups."""
        return self.assets(self.albums, self.songs) | {v["ref"] for v in self.parked.values()} | {
            v for k, v in self.config["values"].items() if SCHEMA[k]["kind"] == "asset" and v.startswith("/albums/")}

    def backup(self, destination=None):
        """Save a self-contained local snapshot, only exposing completed backups."""
        from datetime import datetime
        folder = (destination or self.root / "backups") / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6])
        for url in self.assets_used():
            target = folder / url[1:]
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(self.path(url), target)
        write_json(folder / "state.json", {k: getattr(self, k) for k in self.fields})
        return folder.name

    def restore(self, name):
        """Stage a prior backup for review. No release or Git history is rewritten."""
        if not re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{6}", name):
            raise ValueError("Invalid backup.")
        folder = self.root / "backups" / name
        state = load_json(folder / "state.json")
        for k in self.fields:
            setattr(self, k, state[k])
        self.refs = {}
        for url in self.assets_used():
            self.path(url)
            source = folder / url[1:]
            if url.endswith(".json"):
                current = self.public / url[1:]
                if not current.exists() or source.read_bytes() != current.read_bytes():
                    self.store_ref(url, load_json(source))
            else:
                imported = self.import_asset(source, artwork=url.startswith("/albums/"))
                if url != (imported if isinstance(imported, str) else imported["url"]):
                    raise ValueError("Backup media checksum failed.")
        self.configure(self.config)

    def summary(self):
        """Describe differences against the current release without regenerating anything."""
        changes = []
        for before, after in zip(self.baseline, [self.albums, self.songs]):
            old = {s["id"]: s for s in before}
            for row in after:
                prior = old.pop(row["id"], None)
                if row != prior:
                    keys = [k for k in row.keys() | (prior or {}).keys() if row.get(k) != (prior or {}).get(k)]
                    changes.append(("+ " if not prior else "Δ ") + row["title"] + " · " + ", ".join(sorted(keys)))
                if after is self.songs and (row["id"] in self.cues or row.get("ref") in self.refs):
                    changes.append("♫ " + row["title"])
            changes.extend("− " + s["title"] for s in old.values())
            if [s["id"] for s in before] != [s["id"] for s in after]:
                changes.append("Collection order / סדר התוכן")
        for scope in ("values", "songs"):
            old, new = self.base_config[scope], self.config[scope]
            changes.extend("⚙ " + k for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k))
        return changes
