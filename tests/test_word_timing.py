"""Check the hand-marked pilot and preserve the published lyric timing contract."""
import json
from pathlib import Path
from statistics import mean
import unittest

from scripts.album_manager_data import validate_words


class WordTimingTests(unittest.TestCase):
    def test_alignment_improves_hand_marked_phrase_entrances(self):
        references = json.loads(Path("tests/lyrics-onsets.json").read_text())
        for song, measured in references.items():
            ref = json.loads(Path(f"public/songs/{song}.json").read_text(encoding="utf8"))
            baseline, improved = [], []
            for cue, landmark in measured.items():
                old = ref["lines"][int(cue)][0]
                first = next((word for word in ref["words"].get(cue, []) if word[0] == 0), None)
                baseline.append(abs(old - landmark))
                improved.append(abs((first[1] if first else old) - landmark))
            print(f"{song} n={len(baseline)} MAE {mean(baseline):.3f}s -> {mean(improved):.3f}s")
            self.assertLess(mean(improved), mean(baseline) * .75)

    def test_catalog_has_valid_words_and_persisted_corrections(self):
        catalog = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
        for song in catalog:
            if not song.get("ref"):
                continue
            ref = json.loads(Path("public" + song["ref"]).read_text(encoding="utf8"))
            if not ref.get("words"):
                continue
            validate_words(ref["words"], ref["lines"], song["back"]["duration"])
            corrections = json.loads(Path(f"corrections/{song['id']}.json").read_text(encoding="utf8"))
            self.assertEqual(corrections["words"], ref["words"])

    def test_reviewed_phoneme_anchors_must_be_monotonic(self):
        lines = [[0, 2, "שלום Hi"]]
        validate_words({"0": [[0, .1, 1, [[.4, .3], [.6, .7]]]]}, lines, 2)
        with self.assertRaises(ValueError):
            validate_words({"0": [[0, .1, 1, [[.4, .7], [.6, .3]]]]}, lines, 2)
