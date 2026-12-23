"""Acoustic regressions for real recordings and controlled frame sequences."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from scripts.album_manager_data import CatalogDraft, load_json, write_json
from scripts.benchmark_auto import measure, summary
from scripts.import_album import add_word_estimates
from scripts.vocal_alignment import Match, _overlapping_chorus, decode_phrases, phrases, render, synchronize


class VocalTests(TestCase):
    def test_first_frame_cannot_be_reused_across_turns(self):
        scores = {"a": np.array([4., -np.inf, -np.inf, -np.inf])}
        matches = decode_phrases(phrases(["a", "a"]), scores, np.isfinite(scores["a"]))
        self.assertEqual([m.first for m in matches], [0])

    def test_repeated_chorus_requires_evidence_under_the_other_singer(self):
        lines = ["a", "b", "c", "yes"] * 2 + ["no"]
        spans = [(Match(i, 0, a, a+9, 3.), a, a+10)
                 for i, a in enumerate([0, 20, 40, 60, 100, 120, 140, None, 160]) if a is not None]
        active = np.ones(200, dtype=bool)
        scores = {c: np.full(200, -np.inf) for c in "yes"}
        args = (lines, phrases(lines), spans, scores, active, active, active)
        self.assertFalse(_overlapping_chorus(*args))
        for i, c in enumerate("yes"):
            scores[c][160 + 3*i] = 4
        [(word, start, end)] = _overlapping_chorus(*args)
        self.assertEqual(word.line, 7)
        self.assertLess(start, 170)
        self.assertGreater(end, 160)

    def test_album_acoustic_landmarks_and_instrumentals(self):
        rows = []
        for sid, labels in load_json(Path("tests/lyric-audit.json")).items():
            ref = load_json(Path(f"public/songs/{sid}.json"))
            row = measure(ref, labels)
            self.assertEqual(row["sweepSeconds"], 0, sid)
            self.assertLess(summary([row])["entrance"]["mae"], 130, sid)
            rows.append(row)
        stats = summary(rows)
        self.assertEqual(stats["entrance"]["n"], 115)
        self.assertLess(stats["entrance"]["mae"], 80)
        self.assertLess(stats["entrance"]["p90"], 180)
        self.assertLess(stats["word"]["mae"], 100)
        self.assertGreaterEqual(stats["word"]["within200"], 40)

    def test_attribution_unison_and_unmatched_text(self):
        song = load_json(Path("public/songs/8ff941e900c3450d.json"))
        spans = {slot: times for field in ("words", "estimatedWords")
                 for slot, *times in song[field]["14"]}
        self.assertNotIn(7, spans)
        self.assertEqual(spans[3], spans[8])
        self.assertEqual(spans[6], spans[11])
        cast = load_json(Path("public/songs/437ca5da128044b6.json"))
        self.assertIn(5, cast["vocalOnly"])
        self.assertEqual(cast["lines"][5][0], cast["lines"][5][1])
        for field in ("words", "estimatedWords"):
            self.assertNotIn("5", cast[field])
        groups = phrases(["Singer: Yes yes (Guest: כן כן) [music]"])
        self.assertEqual([g.words for g in groups],
                         [[(1, "yes"), (2, "yes")], [(4, "כן"), (5, "כן")]])

    def test_ordered_repeats_and_no_progress_in_a_loud_instrumental(self):
        # The accompaniment has the same level throughout. Only the two
        # sung regions have model support, with Hebrew heard as Latin.
        vocab = {"<blank>": 0, "<unk>": 1, "l": 2, "a": 3, "ל": 4, "א": 5}
        song = np.full((400, len(vocab)), -16.)
        song[:, 0] = 0
        speech = np.full((400, 2), -12.)
        for start in (50, 310):
            song[start:start+26, 0] = -4
            song[start:start+12, 2] = -.1
            song[start+12:start+26, 3] = -.1
            speech[start+2, 0] = speech[start+14, 1] = -.05
        text = ["Lead: la", "[Instrumental]", "קול: לא"]
        result = synchronize(text, [song, song], vocab, [speech, speech], {"ל": 0, "א": 1},
                             np.ones(400*320)*.1, .5, 7.5)
        self.assertEqual([c[2] for c in result["lines"]], text)
        self.assertTrue(.35 < result["lines"][0][0] < .65)
        self.assertLess(result["lines"][0][1], 1.3)
        self.assertEqual(*result["lines"][1][:2])
        self.assertTrue(5.55 < result["lines"][2][0] < 5.85)
        self.assertEqual(result["words"]["2"][0][0], 1)
        song[:, 0] = 0
        song[:, 2:] = -16
        silent = synchronize(text, [song, song], vocab, [speech, speech], {"ל": 0, "א": 1},
                             np.zeros(400*320), 0, 8)
        self.assertFalse(silent["words"] or silent["estimatedWords"])

    def test_edge_clipping_and_no_interpolation_on_closed_rows(self):
        data = render(["intro voice", "music", "end"], [
            (Match(0, 0, 0, 9, 3.), 0, 10), (Match(0, 1, 10, 49, 1.), 10, 50),
            (Match(2, 0, 110, 139, 3.), 110, 140)], .5, 2)
        self.assertEqual(data["estimatedWords"], {"0": [[1, 0, .5]]})
        self.assertEqual(data["words"]["2"], [[0, 1.7, 2]])
        self.assertEqual(data["previewWords"]["0"][0], [0, -.5, -.3])
        self.assertEqual(data["previewWords"]["2"], [[0, 1.7, 2.3]])
        add_word_estimates(data, None, None, 2)
        self.assertEqual(data["estimatedWords"], {"0": [[1, 0, .5]]})

    def test_manager_import_replay_and_edits(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            song = dict(id="song", ref="/songs/song.json", title="Song", artist="Artist", offset=.5,
                        original={"url": "/songs/mix.mp3"}, back={"url": "/songs/back.mp3", "duration": 8})
            write_json(root/"catalog.json", [song])
            write_json(root/"albums.json", [])
            write_json(root/"songs/song.json", {"lines": [], "checks": [[8000, .8]]*3,
                                               "offset": .5, "pitch": [64]*200})
            for role in ("mix", "back"):
                (root/f"songs/{role}.mp3").touch()
            draft = CatalogDraft(root/"draft", root)
            draft.cues["song"] = [[None, None, "Singer: hi"], [None, None, "[music]"]]
            result = dict(lines=[[1, 2, "Singer: hi"], [2, 2, "[music]"]], vocalOnly=[0, 1],
                          words={}, estimatedWords={"0": [[1, 1, 2]]})
            draft.automatic = Mock()
            draft.automatic.align.return_value = dict(result, estimatedWords={"0": [[1, 1, 9]]})
            with self.assertRaises(ValueError):
                draft.auto_sync(song)
            self.assertIsNone(draft.cues["song"][0][0])
            draft.automatic.align.return_value = result
            draft.auto_sync(song)
            self.assertEqual(draft.automatic.align.call_args.args[-1], ["Singer: hi", "[music]"])
            draft = CatalogDraft(root/"draft", root)
            draft.validate()
            put, _ = draft.release_files("1.0.1", "2026-12-23", "Fixture")
            self.assertEqual(put[root/"songs/song.json"]["estimatedWords"], result["estimatedWords"])
            self.assertEqual(put[Path("corrections/song.json")]["vocalOnly"], [0, 1])
            draft.save_word_timings(song, {"0": [[1, 1.1, 2]]})
            self.assertNotIn("estimatedWords", draft.word_drafts["song"])
            draft.cues["song"][0][2] = "Edited"
            self.assertEqual(draft.timing_metadata(song, draft.lyrics(song), {})["vocalOnly"], [1])
            self.assertEqual(load_json(root/"songs/song.json")["lines"], [])

