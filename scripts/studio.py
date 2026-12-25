"""InvarBeat Studio: local-only editor and separate read-only static preview."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
import json
import mimetypes
import os
from pathlib import Path
import re
from secrets import token_urlsafe
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from urllib.parse import urlsplit, unquote
import webbrowser

from .album_manager_data import git, load_json, write_json
from .lyric_sync import _model_location
from .studio_data import Studio, SCHEMA, ROOT, unpack, AUDIO, ART
from .studio_release import release, monitor

UI = Path(__file__).with_name("studio_ui")


def diagnostics():
    """Only report availability, never credential values or local model paths."""
    return {"Python": sys.version.split()[0], **{n: bool(shutil.which(n)) for n in ("git", "node", "npm")},
            "npm ci": Path("node_modules/vite").is_dir(),
            **{m: bool(find_spec(m)) for m in ("torch", "transformers", "safetensors")},
            "Sylla": bool(_model_location("INVARBEAT_SYLLA_PATH", "radiant-lyrics/sylla-600m-v1", "model.safetensors")),
            "Hebrew CTC": bool(_model_location("INVARBEAT_HEBREW_CTC_PATH",
                                              "imvladikon/wav2vec2-xls-r-300m-hebrew", "model.safetensors"))}


class Controller:
    """Serialize revision-checked writes and checkpoint background processing per track."""

    def __init__(self, root=ROOT):
        self.root = root
        self.pending = root / "pending.json"
        self.lock = Lock()
        self.cancel = Event()
        self.job = dict(active=False)
        self.token = "/" + token_urlsafe(32) + "/"
        draft = Studio(root)
        if not draft.pointer.exists():
            draft.persist()
        self.preview = {}
        self.env = diagnostics()
        self.branch = git("branch", "--show-current")

    def state(self):
        """Return only editable metadata, schema and diagnostics."""
        d = Studio(self.root)
        return dict(schema=SCHEMA, revision=d.history["revision"], undo=bool(d.history["undo"]),
                    redo=bool(d.history["redo"]), albums=d.albums, songs=d.songs,
                    lyrics={s["id"]: d.lyrics(s) for s in d.songs}, config=d.config,
                    changes=d.summary(), reports=d.reports, environment=self.env,
                    backups=sorted([p.parent.name for p in (self.root / "backups").glob("*/state.json")], reverse=True),
                    pending=self.pending.exists(), branch=self.branch,
                    version=load_json(Path("public/version.json"))["version"],
                    preview=self.preview_url, job=self.job)

    def log(self, event, message):
        """Append a local structured event without storing upload bodies or session keys."""
        item = dict(time=datetime.now(timezone.utc).isoformat(), event=event, message=message)
        with (self.root / "events.jsonl").open("a", encoding="utf8") as out:
            print(json.dumps(item, ensure_ascii=False), file=out)

    def progress(self, message, done=0, total=0):
        """Publish a job checkpoint for the polling browser."""
        self.job.update(message=message, done=done, total=total)
        self.log(self.job["action"], message)

    def batch(self, d, data):
        ids = data["ids"]
        errors = []
        for index, sid in enumerate(ids):
            if self.cancel.is_set():
                return "Paused / מושהה"
            song = next((s for s in d.songs if s["id"] == sid), None)
            if not song:
                continue
            self.progress(song["title"], index, len(ids))
            try:
                d.process(song, data.get("preset", "full"), data.get("gap", 3), data.get("force", False))
            except Exception as exc:
                errors.append((sid, song["title"] + " · " + str(exc)))
            data["ids"] = [k for k, _ in errors] + ids[index+1:]
            write_json(self.pending, data)
        if errors:
            raise ValueError("\n".join(msg for _, msg in errors))
        self.pending.unlink(missing_ok=True)
        return "Complete / הושלם"

    def background(self, action, d, data):
        try:
            result = "OK"
            if action == "batch":
                result = self.batch(d, data)
            elif action == "backup":
                result = d.backup()
            elif action == "restore":
                d.restore(data["name"])
                d.persist()
            elif action == "monitor":
                result = monitor(data["host"], load_json(Path("public/version.json"))["version"],
                                 self.progress, self.cancel.is_set)
            elif action in ("check", "publish"):
                phrase = data.get("confirmation") if action == "publish" else ""
                if action == "publish" and not phrase:
                    raise ValueError("Missing confirmation.")
                result = release(d, data["version"], data["note"], self.progress, phrase)
            elif action == "validate":
                d.validate()
            if action in ("restore", "publish"):
                self.pending.unlink(missing_ok=True)
            self.progress(result)
        except Exception as exc:
            self.job["error"] = True
            self.progress(str(exc) or type(exc).__name__)
        finally:
            self.job["active"] = False

    def overlay(self, d):
        """Overlay the built app with current assets and validated edited cue files."""
        overlay = {"/catalog.json": d.songs, "/albums.json": d.albums}
        for url in d.assets_used():
            overlay[url] = d.path(url)
        for s in d.songs:
            if s.get("ref") and s["id"] in d.cues:
                ref = load_json(d.path(s["ref"]))
                ref.update(lines=d.lyrics(s), words=d.word_timings(s))
                if any(a is None or b is None for a, b, _ in ref["lines"]):
                    ref.update(lines=[], words={})
                overlay[s["ref"]] = d.complete_words(s, ref)
        config = json.dumps(d.config).replace("<", r"\u003c")
        html = Path("dist/index.html").read_text(encoding="utf8")
        overlay["/"] = html.replace("</head>", '<script type="application/json" id="studio-config">' + config +
                                    '</script></head>').encode()
        manifest = load_json(Path("dist/manifest.webmanifest"))
        values = {k: v["default"] for k, v in SCHEMA.items()} | d.config["values"]
        manifest.update(name=values["brand"], short_name=values["brand"], display=values["display"],
                        theme_color=values["pwa"], background_color=values["pwa"])
        overlay["/manifest.webmanifest"] = manifest
        self.preview = overlay

    def action(self, data, files=()):
        """Apply a closed set of draft actions. All asset paths originate on the server."""
        with self.lock:
            action = data["action"]
            if action == "cancel":
                if self.job.get("action") in ("batch", "monitor"):
                    self.cancel.set()
                return {}
            if self.job["active"]:
                raise ValueError("Job running / פעולה בתהליך")
            d = Studio(self.root)
            if data["revision"] != d.history["revision"]:
                raise ValueError("Another edit was saved. Reload before editing. / יש לרענן את הדף.")
            if action == "preview":
                self.overlay(d)
                return {}
            if action in ("undo", "redo"):
                d.travel(action)
            elif action in ("batch", "backup", "restore", "check", "publish", "validate", "monitor"):
                if action == "batch":
                    if data.get("resume"):
                        data = load_json(self.pending)
                    else:
                        if not data["ids"] or not set(data["ids"]) <= {s["id"] for s in d.songs}:
                            raise ValueError("Select songs.")
                        write_json(self.pending, data)
                self.cancel.clear()
                self.job = dict(action=action, active=True, message=action)
                Thread(target=self.background, args=(action, d, data)).start()
                return {"started": True}
            else:
                result = {}
                if action == "update":
                    d.update(data)
                elif action == "artist":
                    for kind, rows in (("song", d.songs), ("album", d.albums)):
                        if kind in data["targets"]:
                            ids = [row["id"] for row in rows if row["artist"] == data["before"]]
                            d.update(dict(kind=kind, ids=ids, changes=dict(artist=data["after"])))
                elif action == "config":
                    d.configure(data["config"])
                elif action == "import":
                    with TemporaryDirectory(dir=self.root) as spool:
                        ids, skipped = d.ingest(unpack(files, Path(spool)), data.get("album"), data.get("artist"))
                    result.update(ids=ids, skipped=skipped)
                elif action == "asset":
                    (name, path), = files
                    role = data["role"]
                    if role in ("original", "back"):
                        d.replace(d.song(data["id"]), role, dict(d.import_asset(path), name=name))
                    elif role in ("cover", "trackArt"):
                        rows = d.albums if role == "cover" else d.songs
                        next(a for a in rows if a["id"] == data["id"])["artwork"] = d.import_asset(path, artwork=True)
                    elif role in ("logo", "favicon"):
                        d.config["values"][role] = d.import_asset(path, artwork=True)
                    else:
                        raise ValueError("Unsupported asset.")
                else:
                    raise ValueError("Unknown operation.")
                d.persist()
                self.log(action, d.history["revision"])
                return result
            return {}


class Handler(BaseHTTPRequestHandler):
    """Loopback-only HTTP with strict Host, capability, same-origin POST and bounded bodies."""

    def log_message(self, *_):
        pass

    def send(self, data, mime="application/json", status=200):
        """Serve bytes or a single media range without shared caching."""
        if isinstance(data, Path):
            if not data.is_file():
                return self.send_error(404)
            data = data.read_bytes()
        elif not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        size = len(data)
        start, end = 0, size
        if value := self.headers.get("Range"):
            match = re.fullmatch(r"bytes=(\d+)-(\d*)", value)
            if not match:
                return self.send_error(416)
            start = int(match[1])
            end = min(size, int(match[2])+1) if match[2] else size
            if start >= end:
                return self.send_error(416)
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if not self.server.preview:
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                             "base-uri 'none'; form-action 'none'; frame-src " + self.server.app.preview_url)
        self.send_header("Content-Length", str(end-start))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end-1}/{size}")
        self.end_headers()
        self.wfile.write(data[start:end])

    def do_GET(self):
        app = self.server.app
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/favicon.ico":
            return self.send(Path("public/logo.svg"), "image/svg+xml")
        if self.server.preview:
            if not app.preview:
                return self.send_error(404)
            if path in app.preview:
                data = app.preview[path]
            elif re.fullmatch(r"/(?:assets/)?[\w.-]+\.[a-zA-Z0-9]+", path) and path not in ("/sw.js", "/index.html"):
                data = Path("dist") / path[1:]
            else:
                return self.send_error(404)
            return self.send(data, "text/html; charset=utf-8" if path == "/" else mime(path))
        if not path.startswith(app.token):
            return self.send_error(404)
        route = path[len(app.token):]
        if route in ("", "studio.css", "studio.js"):
            file = UI / (route or "index.html")
            return self.send(file, mime(str(file)) + "; charset=utf-8")
        if route == "state":
            return self.send(app.state())
        if route == "job":
            return self.send(app.job)
        if re.fullmatch(r"(albums|songs)/[\w-]+\.[a-zA-Z0-9]+", route):
            d = Studio(app.root)
            if "/" + route in d.assets_used():
                return self.send(d.path("/" + route), mime(route))
        self.send_error(404)

    def do_POST(self):
        app = self.server.app
        if (self.server.preview or self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.path not in (app.token + "action", app.token + "upload")):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if self.path.endswith("upload"):
                name = Path(unquote(self.headers["X-Name"]).replace("\\", "/")).name
                ext = Path(name).suffix.lower()
                if ext not in ART | AUDIO | {".zip", ".txt", ".tsv"} or not 0 < length <= (512_000_000 if ext == ".zip" else 100_000_000):
                    raise ValueError("Unsupported file or size · " + name)
                folder = app.root / "uploads"
                folder.mkdir(exist_ok=True)
                key = token_urlsafe(18)
                file = folder / (key + ext)
                with file.open("xb") as out:
                    while length:
                        chunk = self.rfile.read(min(length, 1024*1024))
                        if not chunk:
                            raise ValueError("Incomplete upload.")
                        out.write(chunk)
                        length -= len(chunk)
                return self.send(dict(key=key, name=name))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 4_000_000:
                raise ValueError("Invalid request.")
            data = json.loads(self.rfile.read(length))
            files = []
            for item in data.pop("files", []):
                ext = Path(item["name"]).suffix.lower()
                if not re.fullmatch(r"[\w-]{24}", item["key"]) or ext not in AUDIO | ART | {".txt", ".tsv", ".zip"}:
                    raise ValueError("Invalid file.")
                files.append((item["name"], app.root / "uploads" / (item["key"] + ext)))
            try:
                result = app.action(data, files)
            finally:
                for _, path in files:
                    path.unlink(missing_ok=True)
            self.send(result)
        except Exception as exc:
            self.send({"error": str(exc) or type(exc).__name__}, status=400)


def mime(path):
    """Use browser-compatible types even with Windows registry overrides."""
    return {".js": "text/javascript", ".css": "text/css", ".webmanifest": "application/manifest+json",
            ".svg": "image/svg+xml", ".mp3": "audio/mpeg"}.get(Path(path).suffix, mimetypes.guess_type(path)[0] or "application/octet-stream")


def serve(root=ROOT):
    """Start separate random loopback origins and return both server handles."""
    app = Controller(root)
    servers = []
    for preview in (True, False):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.app, server.preview = app, preview
        server.host = "127.0.0.1:" + str(server.server_port)
        if preview:
            app.preview_url = "http://" + server.host
        servers.append(server)
        Thread(target=server.serve_forever, daemon=True).start()
    return "http://" + server.host + app.token, servers


def main():
    """Launch on Windows or Linux from a prepared checkout."""
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = (ROOT / "studio.lock").open("a+b")
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not Path("dist/index.html").exists() or load_json(Path("dist/version.json")) != load_json(Path("public/version.json")):
        subprocess.run([shutil.which("npm.cmd" if os.name == "nt" else "npm"), "run", "build"], check=True)
    url, servers = serve()
    print(url, flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        while True:
            Event().wait(1)
    except KeyboardInterrupt:
        for server in servers:
            server.shutdown()
        lock.close()


if __name__ == "__main__":
    main()
