"""Exercise saved original-clock progress, reviewed import, and media seeking."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import wave

from scripts.album_manager_data import CatalogDraft, write_json
from scripts.lyric_sync import LyricSync, SyncWords, sync_source
from scripts.lyric_sync_server import serve_sync


class SyncTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        public = root / "public"
        write_json(public / "catalog.json", [])
        write_json(public / "albums.json", [])
        self.draft = CatalogDraft(root / "draft", public)
        self.audio = root / "file.wav"
        with wave.open(str(self.audio), "wb") as handle:
            handle.setparams((1, 2, 16000, 0, "NONE", ""))
            handle.writeframes(b"\0" * 160000)
        track = self.draft.import_asset(self.audio)
        self.song = {"id": "sync-test", "title": "Song", "artist": "Artist", "original": track,
                     "back": track, "offset": .5, "ref": "/songs/ref.json"}
        self.draft.songs.append(self.song)
        write_json(self.draft.path(self.song["ref"], staged=True), {"lines": []})
        self.lines = [[None, None, "שלום  עולם"], [None, None, "<b> exact"], [None, None, "סוף"]]
        self.draft.cues[self.song["id"]] = self.lines

    def session(self):
        session = LyricSync(self.draft, self.song, align=False)
        self.addCleanup(session.close)
        return session

    def test_stamp_undo_seek_and_resume(self):
        sync = self.session()
        sync.action({"op": "stamp", "time": 1})
        sync.action({"op": "stamp", "time": 2})
        self.assertEqual(sync.state()["timings"], {"0": [1, 2], "1": [2, None]})
        self.assertEqual(sync.state()["cursor"], 2)
        sync.action({"op": "undo"})
        self.assertEqual(sync.state()["timings"], {"0": [1, None]})
        with self.assertRaisesRegex(ValueError, "order"):
            sync.action({"op": "stamp", "time": .8})
        sync.action({"op": "stamp", "time": 2})
        sync.action({"op": "end", "time": 2.8})
        sync.action({"op": "playhead", "time": 2.45})
        again = self.session()
        self.assertEqual(again.state()["timings"], {"0": [1, 2], "1": [2, 2.8]})
        self.assertEqual(again.state()["playhead"], 2.45)
        self.assertEqual(again.state()["cursor"], 2)
        self.assertTrue(again.state()["canUndo"])
        self.assertEqual(self.draft.lyrics(self.song), self.lines)

    def test_review_then_apply_confirmed_pair_without_exporting_estimates(self):
        report = self.draft.folder / "reviews" / (self.song["id"] + ".ctc.json")
        write_json(report, {"source": sync_source(self.song), "lines": self.lines,
                            "review": [{"line": 0, "originalProposal": [1, 2]}]})
        sync = self.session()
        self.assertEqual(sync.state()["proposals"], {"0": [1, 2]})
        self.assertEqual(sync.state()["timings"], {})
        sync.action({"op": "accept", "source": "proposal"})
        sync.data["wordResults"]["0"] = {"bounds": [1, 2], "words": [[0, 1.05, 1.35]],
                                         "estimates": [[1, 1.4, 1.9]]}
        write_json(sync.path, sync.data)
        self.assertEqual(sync.apply(self.draft, self.song), 1)
        self.assertEqual(self.draft.lyrics(self.song)[0], [.5, 1.5, self.lines[0][2]])
        self.assertEqual(self.draft.lyrics(self.song)[1:], self.lines[1:])
        self.assertEqual(self.draft.word_timings(self.song), {"0": [[0, .55, .85]]})
        self.assertEqual(self.draft.path(self.song["original"]["url"]).read_bytes(), self.audio.read_bytes())
        self.song.pop("ref")
        reopened = self.session()
        self.assertEqual(reopened.state()["timings"], {"0": [1, 2]})
        self.assertEqual(reopened.state()["wordResults"], {})
        self.assertEqual(reopened.state()["proposals"], {})
        with self.assertRaisesRegex(ValueError, "verified"):
            reopened.apply(self.draft, self.song)

    def test_loopback_media_range_and_same_origin_mutation(self):
        sync = self.session()
        url, close = serve_sync(sync)
        self.addCleanup(close)
        with urlopen(Request(url + "audio", headers={"Range": "bytes=4-11"})) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.headers["Accept-Ranges"], "bytes")
            self.assertEqual(response.read(), self.audio.read_bytes()[4:12])
        payload = json.dumps({"op": "stamp", "time": 1}).encode()
        headers = {"Content-Type": "application/json"}
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(url + "state", data=payload, headers=headers))
        self.assertEqual(error.exception.code, 404)
        headers["Origin"] = "http://" + urlsplit(url).netloc
        with urlopen(Request(url + "state", data=payload, headers=headers)) as response:
            self.assertEqual(json.load(response)["timings"], {"0": [1, None]})

    def test_original_only_estimates_omit_speaker_labels(self):
        align = SyncWords(self.audio, None, None, self.draft.folder)
        results, error = align({"0": [1, 2]}, ["תלמידים: שלום עולם"])
        self.assertEqual(error, "")
        self.assertEqual(results["0"]["words"], [])
        self.assertEqual([w[0] for w in results["0"]["estimates"]], [1, 2])
        self.assertEqual(results["0"]["estimates"][0][1], 1)
        self.assertEqual(results["0"]["estimates"][-1][2], 2)
