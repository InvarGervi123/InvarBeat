"""Regression coverage for drafts, cue validation, and confirmed local Git publishing."""
from contextlib import chdir
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from scripts.album_manager_data import CatalogDraft, lyric_rows, validate_cues, write_json


class ManagerTests(unittest.TestCase):
    """Use disposable fixtures and a file-based Git remote."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.checkout = self.root / "project"
        self.checkout.mkdir()
        cwd = chdir(self.checkout)
        cwd.__enter__()
        self.addCleanup(cwd.__exit__, None, None, None)
        write_json(Path("public/catalog.json"), [])
        write_json(Path("public/albums.json"), [])
        write_json(Path("public/version.json"), {"version": "1.0.0"})

    def test_draft_import_generate_preview_and_validation(self):
        source = self.root / "source.wav"
        with wave.open(str(source), "wb") as handle:
            handle.setparams((1, 2, 16000, 0, "NONE", ""))
            handle.writeframes(b"\x00\x00" * 32000)
        draft = CatalogDraft()
        imported = draft.import_asset(source)
        song = {"id": draft.new_id(), "title": "Title", "artist": "Artist", "art": 9}
        draft.songs.append(song)
        draft.change_audio(song, "original", imported)
        draft.change_audio(song, "back", imported)
        ref = dict(checks=[[0, .9]] * 3, pitch=[64] * 50, offset=0, lines=[])
        draft.cues[song["id"]] = [[0, 1, "שלום"]]
        with patch("scripts.album_manager_data.cached_reference", return_value=ref) as analyze:
            draft.generate(song)
            self.assertEqual(analyze.call_args.kwargs, {"transcribe": False})
        draft.validate()
        preview = draft.preview(song).read_text(encoding="utf8")
        self.assertIn("שלום", preview)
        self.assertIn('const estimates = {"0": [[0, 0.0, 1.0]]}', preview)
        put, _ = draft.release_files("1.0.1", "2026-12-17", "Fixture")
        public_ref = put[Path("public" + song["ref"])]
        self.assertEqual(public_ref["estimatedWords"], {"0": [[0, 0, 1]]})
        # A reviewed correction supersedes its estimate automatically.
        draft.save_word_timings(song, {"0": [[0, .1, .9]]})
        put, _ = draft.release_files("1.0.1", "2026-12-17", "Fixture")
        public_ref = put[Path("public" + song["ref"])]
        self.assertEqual(public_ref["words"], {"0": [[0, .1, .9]]})
        self.assertNotIn("estimatedWords", public_ref)
        self.assertEqual(CatalogDraft().lyrics(song), [[0, 1, "שלום"]])
        self.assertEqual(json.loads(Path("public/catalog.json").read_text()), [])
        draft.change_audio(song, "original", None)
        self.assertNotIn("ref", song)
        self.assertTrue(source.exists())
        with self.assertRaisesRegex(ValueError, "Generate a reference"):
            draft.validate()

    def test_lyrics_preserve_words_and_require_a_valid_timeline(self):
        file = self.root / "lyrics.md"
        file.write_text("Other:\nother\n\nTitle:\nhello:\\\nagain\n", encoding="utf8")
        self.assertEqual(lyric_rows(file, "Title"), [[None, None, "hello:"], [None, None, "again"]])
        with self.assertRaises(ValueError):
            validate_cues([[0, 2, "one"], [1, 2.5, "two"]], 3)
        with self.assertRaises(ValueError):
            validate_cues([[0, None, "untimed"]], 3)
        validate_cues([[0, 1, "one"], [1, 2.5, "two"]], 3)

    def test_artwork_import_accepts_static_svg_and_rejects_active_content(self):
        artifact = self.root / "cover.svg"
        static = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="4" /></svg>'
        artifact.write_bytes(static)
        draft = CatalogDraft()
        url = draft.import_asset(artifact, artwork=True)
        self.assertTrue(url.endswith(".svg"))
        self.assertEqual(draft.path(url).read_bytes(), static)
        for active in (b'<script>alert(1)</script>', b'<rect style="fill:red" />',
                       b'<rect fill="url(https://example.com/remote.svg)" />'):
            artifact.write_bytes(static.replace(b"</svg>", active + b"</svg>"))
            with self.assertRaisesRegex(ValueError, "static SVG"):
                draft.import_asset(artifact, artwork=True)

    def test_hebrew_alignment_stages_proposals(self):
        draft = CatalogDraft()
        song = {"id": "song", "ref": "/songs/song.json", "offset": 0,
                "original": {"url": "/songs/mix.mp3"}, "back": {"url": "/songs/back.mp3", "duration": 10}}
        write_json(Path("public/songs/song.json"), {"lines": []})
        cues = [[None, None, "שלום עולם"]]
        draft.cues["song"] = cues
        draft.aligner = SimpleNamespace(model=object())
        proposal = {"reviewOnly": True, "lines": [[1, 2, "שלום עולם"]]}
        environment = {"INVARBEAT_HEBREW_CTC_PATH": "ctc", "INVARBEAT_HEBREW_WHISPER_PATH": "whisper"}
        with (patch("scripts.album_manager_data.os.environ", environment),
              patch("scripts.align_ctc.HebrewLyricAligner") as aligner):
            aligner.return_value.propose.return_value = proposal
            self.assertEqual(draft.align_untimed(song), proposal)
        self.assertEqual(draft.lyrics(song), [[1, 2, "שלום עולם"]])
        report = draft.folder / "reviews" / "song.ctc-gaps.json"
        self.assertEqual(json.loads(report.read_text(encoding="utf8")), proposal)

    def test_release_pushes_to_configured_main(self):
        def git(*args):
            return subprocess.check_output(["git", *args], stderr=subprocess.STDOUT, text=True).strip()

        git("init", "-b", "main")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.test")
        remote = self.root / "remote.git"
        git("init", "--bare", str(remote))
        git("remote", "add", "origin", str(remote))
        Path(".gitignore").write_text(".cache/\n")
        Path("CHANGELOG.md").write_text("# Changelog\n")
        write_json(Path("package.json"), {"version": "1.0.0", "scripts": {"build": "node --version"}})
        write_json(Path("package-lock.json"), {"version": "1.0.0", "packages": {"": {"version": "1.0.0"}}})
        git("add", ".")
        git("commit", "-m", "Initial")
        git("push", "-u", "origin", "main")
        draft = CatalogDraft()
        draft.albums.append({"id": "second", "title": "Second collection", "artist": "Artist"})
        Path("release-note.txt").write_text("Staged release material.")
        git("add", "release-note.txt")
        with self.assertRaisesRegex(ValueError, "staged changes"):
            draft.publish("1.0.1", "2026-12-15", "Added a collection.")
        before = git("status", "--porcelain"), git("write-tree"), Path("package.json").read_bytes()
        run = subprocess.run

        def fail_build(args, **kwargs):
            if args[1:] == ["run", "build"]:
                return subprocess.CompletedProcess(args, 1)
            return run(args, **kwargs)

        with patch("scripts.album_manager_data.subprocess.run", side_effect=fail_build):
            with self.assertRaisesRegex(RuntimeError, "rolled back"):
                draft.publish("1.0.1", "2026-12-15", "Added a collection.", include_staged=True)
        self.assertEqual((git("status", "--porcelain"), git("write-tree"),
                          Path("package.json").read_bytes()), before)
        self.assertEqual(draft.publish("1.0.1", "2026-12-15", "Added a collection.", include_staged=True),
                         git("rev-parse", "--short", "HEAD"))
        self.assertEqual(git("rev-parse", "HEAD"), git("-C", str(remote), "rev-parse", "main"))
        self.assertEqual(git("status", "--porcelain"), "")
        self.assertEqual(CatalogDraft().albums[0]["title"], "Second collection")
