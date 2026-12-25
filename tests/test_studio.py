"""Draft regression checks run both in development and inside release candidates."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from scripts.studio_data import Studio, load_json, write_json, unpack, quality
from scripts.studio_release import prepare, release
from scripts.studio import Controller
from unittest.mock import patch


class StudioTests(TestCase):
    """Use a temporary private workspace and never write to the source catalog."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.d = Studio(self.root)

    def test_catalog_and_history(self):
        d = self.d
        d.validate()
        d.persist()
        previous = d.config
        d.configure(dict(version=0, gate=-38))
        d.persist()
        d.travel("undo")
        self.assertEqual(Studio(self.root).config, previous)
        d.travel("redo")
        self.assertEqual(Studio(self.root).config["values"]["gate"], -38)
        for values in (dict(gate=60), dict(gate=True), dict(logo="../private"), dict(missing="x")):
            with self.assertRaises(ValueError):
                d.configure(dict(version=1, values=values, songs={}))
        with self.assertRaises(ValueError):
            d.configure(dict(version=1, values={}, songs={"missing": dict(volume=90)}))

    def test_empty_draft_backup(self):
        public = self.root / "public"
        for name in ("catalog","albums"):
            write_json(public / (name+".json"), [])
        write_json(public / "version.json", dict(version="0.0.1"))
        write_json(public / "site.json", dict(version=1, values={}, songs={}))
        d = Studio(self.root/"local", public)
        d.update(dict(kind="album", ids=[""], changes=dict(title="Demo", artist="Artist")))
        name = d.backup()
        d.albums.clear()
        d.restore(name)
        d.validate()
        self.assertEqual(d.albums[0]["title"], "Demo")
        with self.assertRaises(ValueError):
            d.restore("../other")

    def test_import_and_mode(self):
        song = next((s for s in self.d.songs if s.get("ref")), None)
        if not song:
            self.skipTest("No playable track")
        ref = song["ref"]
        self.d.mode(song, True)
        self.assertNotIn("ref", song)
        self.d.mode(song, False)
        self.assertEqual(song["ref"], ref)
        with ZipFile(self.root/"demo.zip", "w") as archive:
            archive.writestr("../outside.txt", "abc")
        files = list(unpack([("demo.zip", self.root/"demo.zip")], self.root))
        self.assertEqual(files[0][0],"outside.txt")
        self.assertEqual(files[0][1].parent,self.root)
        self.assertEqual(quality(dict(pitch=[0]*100+[45],offset=1,checks=[[0,.4]]))["gaps"], [[0,4]])

    def test_cancel_resume_and_stale_tab(self):
        app = Controller(self.root)
        draft = Studio(self.root)
        revision = draft.history["revision"]
        app.action(dict(action="config", config=draft.config, revision=revision))
        with self.assertRaisesRegex(ValueError, "Reload"):
            app.action(dict(action="undo", revision=revision))
        songs = [s for s in draft.songs if s.get("ref")][:2]
        if len(songs) < 2:
            self.skipTest("Requires two playable tracks")
        draft = Studio(self.root)
        data = dict(ids=[s["id"] for s in songs], preset="guide")
        app.job["action"]="batch"
        def stop(*args):
            app.cancel.set()
        with patch.object(draft,"process",side_effect=stop):
            self.assertIn("Paused", app.batch(draft,data))
        pending=load_json(app.pending)
        self.assertEqual(pending["ids"], [songs[1]["id"]])
        app.cancel.clear()
        with patch("scripts.studio_data.cached_reference", side_effect=AssertionError("Unexpected analysis")):
            app.batch(draft,pending)
        self.assertFalse(app.pending.exists())
        self.assertIn(songs[1]["id"],Studio(self.root).reports)

    def test_release_guards(self):
        current = load_json(Path("public/version.json"))["version"]
        with self.assertRaises(ValueError):
            prepare(self.d, current, "no")
        with self.assertRaises(ValueError):
            release(self.d, "9.0.0", "no", print, "yes")
