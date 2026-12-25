"""Build candidates in isolation. Only a confirmed main release touches the checkout."""
from contextlib import contextmanager
from datetime import date
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from .album_manager_data import git, load_json, write_json
from .studio_data import Studio


def atomic(path, data):
    """Replace one complete file without copying onto an existing recording."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(uuid4().hex + ".tmp")
    try:
        if isinstance(data, Path):
            shutil.copyfile(data, temp)
        elif isinstance(data, bytes):
            temp.write_bytes(data)
        else:
            write_json(temp, data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def prepare(draft, version, note):
    """Materialize only changed inputs and the versioned release metadata."""
    current = load_json(draft.public / "version.json")["version"]
    if (not re.fullmatch(r"(0|[1-9]\d{0,5})(\.(0|[1-9]\d{0,5})){2}", version)
            or tuple(map(int, version.split("."))) <= tuple(map(int, current.split(".")))
            or not note.strip() or len(note) > 500 or "\n" in note):
        raise ValueError("Enter a higher x.y.z version and a one-line changelog.")
    today = date.today().isoformat()
    put, remove = draft.release_files(version, today, note)
    # Corrections remain private. Keep parked guides available for a later re-enable.
    used = draft.assets_used()
    remove = {p for p in remove if p.is_relative_to(draft.public)
              and "/" + p.relative_to(draft.public).as_posix() not in used and p.exists()}
    for url in used:
        target = draft.public / url[1:]
        if draft.path(url) != target:
            put.setdefault(target, draft.path(url))
    for name, value, before in zip(("albums", "catalog", "site"),
                                   (draft.albums, draft.songs, draft.config),
                                   (*draft.baseline, draft.base_config)):
        path = draft.public / (name + ".json")
        if before == value:
            put.pop(path, None)
        else:
            put[path] = value
    for name in ("package.json", "package-lock.json"):
        data = load_json(Path(name))
        data["version"] = version
        if "" in data.get("packages", {}):
            data["packages"][""]["version"] = version
        put[Path(name)] = data
    path = Path("CHANGELOG.md")
    put[path] = path.read_bytes().replace(b"# Changelog", f"# Changelog\n\n## {version} — {today}\n\n- {note}".encode(), 1)
    return put, remove


@contextmanager
def candidate(draft, put, remove):
    """Use a temporary checkout copy with a local dependency link, never a public server."""
    with TemporaryDirectory(dir=draft.root) as temp:
        folder = Path(temp).resolve()
        for tree in ("public", "src", "scripts", "tests", "corrections"):
            shutil.copytree(tree, folder / tree, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("NOTICE", "LICENSE", "tsconfig.json", "index.html", "package.json",
                     "package-lock.json", "playwright.config.ts"):
            shutil.copyfile(name, folder / name)
        for path, data in put.items():
            atomic(folder / path, data)
        for path in remove:
            (folder / path).unlink(missing_ok=True)
        deps = folder / "node_modules"
        source = Path("node_modules").resolve(strict=True)
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(source), str(deps))
        else:
            deps.symlink_to(source, target_is_directory=True)
        try:
            yield folder
        finally:
            if os.name == "nt":
                deps.rmdir()
            else:
                deps.unlink()


def verify(folder, progress):
    """Run catalog-independent checks and a configurable production browser smoke test."""
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise ValueError("Install Node and npm, then run npm ci.")
    for args in ([npm, "test"], [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_studio.py"],
                 [npm, "run", "build"], ["node", "tests/release-smoke.mjs"]):
        label = " ".join([Path(args[0]).name, *args[1:]])
        progress(label)
        run = subprocess.run(args, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             encoding="utf8", errors="replace", timeout=300)
        if run.returncode:
            raise RuntimeError(label + " failed\n" + run.stdout[-1500:])


def stable(head):
    """Reject concurrent edits, staged companion files and non-main branches."""
    if (git("branch", "--show-current") != "main" or git("status", "--porcelain")
            or git("rev-parse", "HEAD") != head):
        raise ValueError("Use a clean main checkout at the reviewed commit.")


def release(draft, version, note, progress, confirmation=""):
    """Test locally by default. Require the exact release phrase before any network Git action."""
    publish = bool(confirmation)
    if publish and confirmation != "PUSH origin/main " + version:
        raise ValueError("Confirmation must match this release.")
    head = git("rev-parse", "HEAD")
    if publish:
        stable(head)
    progress("Validation / אימות")
    put, remove = prepare(draft, version, note)
    with candidate(draft, put, remove) as folder:
        verify(folder, progress)
        touched = set(put) | remove
        sizes = [((folder / p).stat().st_size, p.as_posix()) for p in put]
        size, largest = max(sizes)
        if size > 100_000_000:
            raise ValueError("File too large · " + largest)
        stats = f"{len(touched)} files · {largest} ({size:,} B)\n" + git("count-objects", "-vH")
        progress(stats)
        if not publish:
            return stats
        stable(head)
        git("fetch", "origin", "main")
        if head != git("rev-parse", "origin/main"):
            raise ValueError("Synchronize main with origin/main and review the draft again.")
        progress("Backup / גיבוי")
        draft.backup()
        previous = Studio(draft.root / "baseline")
        before = previous.backup()
        shutil.copytree(previous.root / "backups" / before, draft.root / "backups" / before)
        stable(head)
        snapshots = {p: p.read_bytes() if p.exists() else None for p in touched}
        progress("Commit / שמירה בגיט")
        try:
            for p in put:
                atomic(p, folder / p)
            for p in remove:
                p.unlink()
            paths = [str(p) for p in touched]
            git("add", "-A", "--", *paths)
            git("commit", "-m", "Publish InvarBeat v" + version, "--only", "--", *paths)
        except Exception:
            if git("rev-parse", "HEAD") == head:
                git("reset", "-q", "HEAD", "--", *paths) if "paths" in locals() else None
                for p, data in snapshots.items():
                    if data is None:
                        p.unlink(missing_ok=True)
                    else:
                        atomic(p, data)
            raise
        draft.pointer.replace(draft.root / ("released-" + head + ".json"))
        fresh = Studio(draft.root)
        fresh.parked = draft.parked
        fresh.cues = {s["id"]: draft.lyrics(s) for s in draft.songs if s.get("listenOnly")}
        fresh.word_drafts = {k: v for k, v in draft.word_drafts.items() if k in fresh.cues}
        fresh.persist()
        progress("Push origin/main")
        try:
            git("push", "origin", "main:main")
        except RuntimeError as exc:
            raise RuntimeError("Committed locally. Resolve authentication or divergence, then git push origin main.") from exc
        return f"{git('rev-parse', '--short', 'HEAD')} · rollback {before}"


def monitor(host, version, progress, cancel):
    """Poll a named Render public site without credentials, redirects or private hosts."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}\.onrender\.com", host):
        raise ValueError("Enter only the hostname, e.g. example.onrender.com")
    for attempt in range(30):
        if cancel():
            return "Stopped / הופסק"
        progress(f"HTTPS · {host} · {attempt + 1}/30")
        conn = http.client.HTTPSConnection(host, timeout=8)
        try:
            def read(path):
                conn.request("GET", path, headers={"Cache-Control": "no-cache"})
                response = conn.getresponse()
                if response.status != 200:
                    raise ValueError(response.status)
                return response.read(128000).decode()
            if json.loads(read("/version.json"))["version"] == version:
                marker = f'name="invarbeat-release" content="{version}"'
                if marker in read(f"/releases/{version}/index.html") and marker in read("/"):
                    return "Verified / אומת · " + version
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        for _ in range(10):
            if cancel():
                return "Stopped / הופסק"
            time.sleep(1)
    raise ValueError("Version still unavailable. Check Render build logs and CDN cache.")
