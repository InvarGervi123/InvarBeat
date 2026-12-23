"""Check packaged media and signal alignment without running transcription."""
import hashlib
import json
from pathlib import Path
import unittest
import numpy as np
from scripts.import_album import alignment, normalize, verified, RATE, pitches


class AlbumTests(unittest.TestCase):
    """Test semantic matching separately from waveform verification."""

    def test_aliases(self):
        self.assertEqual(normalize("INVAR"), normalize("TOXIC קריוקי"))
        self.assertEqual(normalize("סאני"), normalize("SUNNY קריוקי"))
        self.assertEqual(normalize("איירון-ביצה"), normalize("איירון ביצה"))

    def test_offset_and_rejection(self):
        rng = np.random.default_rng(13)
        backing = rng.standard_normal(8 * RATE)
        vocal = np.pad(backing, (3512, 0))
        checks = alignment(vocal, backing)
        self.assertTrue(verified(checks))
        self.assertTrue(all(delay == 3512 for delay, _ in checks))
        self.assertFalse(verified(alignment(rng.standard_normal(len(vocal)), backing)))
        self.assertFalse(verified([(0, .95), (900, .95), (1500, .95)]))

    def test_pitch(self):
        samples = np.sin(2 * np.pi * 220 * np.arange(RATE) / RATE)
        self.assertEqual(np.median(pitches(samples)), 57)

    def test_release(self):
        songs = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
        self.assertEqual(len({s["id"] for s in songs}), len(songs))
        albums = json.loads(Path("public/albums.json").read_text(encoding="utf8"))
        album_ids = {album["id"] for album in albums}
        for song in songs:
            self.assertTrue(song.get("original") or song.get("back"))
            if song.get("albumId"):
                self.assertIn(song["albumId"], album_ids)
            for role in ("original", "back"):
                if not song.get(role):
                    continue
                path = Path("public" + song[role]["url"])
                digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
                self.assertEqual(path.stem, digest)
            if not song.get("ref"):
                continue
            ref = json.loads(Path("public" + song["ref"]).read_text(encoding="utf8"))
            self.assertTrue(verified(ref["checks"]))
            self.assertLess(abs(len(ref["pitch"]) * .04 - song["back"]["duration"]), .05)
            for i, (start, end, _) in enumerate(ref["lines"]):
                if start == end:
                    self.assertIn(i, ref.get("vocalOnly", []))
                    self.assertNotIn(str(i), ref.get("words", {}))
                self.assertTrue(0 <= start <= end <= song["back"]["duration"]+.01)

    def test_official_lyrics(self):
        """Check every shipped cue against the supplied Markdown, in order."""
        expected = {}
        source = Path("corrections/original-lyrics.md").read_text(encoding="utf8")
        for line in source.splitlines():
            if line.endswith(":"):
                title = line[:-1].casefold()
                expected[title] = []
            elif line.removesuffix('\\').strip():
                expected[title].append(line.removesuffix('\\'))
        songs = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
        for song in songs:
            if not song.get("ref") or song["title"].casefold() not in expected or song.get("albumId") != "yam-i-am-unfiltered":
                continue
            with self.subTest(song=song["title"]):
                corrections = Path("corrections") / (song["id"] + ".json")
                corrected = json.loads(corrections.read_text(encoding="utf8"))["lines"]
                ref = json.loads(Path("public" + song["ref"]).read_text(encoding="utf8"))
                self.assertEqual(ref["lines"], corrected)
                self.assertEqual([text for _, _, text in corrected], expected[song["title"].casefold()])
                self.assertTrue(all(a[1] <= b[0] for a, b in zip(corrected, corrected[1:])))

    def test_second_album_import(self):
        """Keep imported pairs, supplied lyrics and the rejected alignment."""
        songs = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
        songs = [song for song in songs if song.get("albumId") == "invarbeat-songs"]
        self.assertEqual(len(songs), 12)
        first = {"אור הזרקור המזרחי", "אמילי גרסא מקוצרת", "ארס מזרחי"}
        self.assertTrue(first <= {song["title"] for song in songs})
        for song in songs:
            self.assertEqual(song["artist"], "ים שמאל" if song["title"] in first else "הלווה בוס (InvarIron)")
        self.assertEqual(sum(bool(song.get("ref")) for song in songs), 11)
        self.assertTrue(all(song.get("original") and song.get("back") for song in songs))
        self.assertEqual([s["title"] for s in songs if not s.get("ref")], ["הג'ינגל של מזיק"])
        for song in songs:
            if song.get("ref"):
                ref = json.loads(Path("public" + song["ref"]).read_text(encoding="utf8"))
                supplied = json.loads(Path("corrections/invarbeat-new-lyrics.json").read_text(encoding="utf8"))[song["title"]]
                self.assertEqual([line[2] for line in ref["lines"]], [line for line in supplied.splitlines() if line.strip()])
                self.assertTrue(all(a[1] <= b[0] for a, b in zip(ref["lines"], ref["lines"][1:])))
                self.assertEqual(ref["vocalOnly"], list(range(len(ref["lines"]))))
                correction = json.loads(Path(f"corrections/{song['id']}.json").read_text(encoding="utf8"))
                for field in ("lines", "words", "estimatedWords", "previewWords", "vocalOnly"):
                    self.assertEqual(ref.get(field), correction.get(field))
                self.assertGreaterEqual(sum(bool(note) for note in ref["pitch"]), 25)
