"""Check the hand-marked pilot and preserve the published lyric timing contract."""
import json
from pathlib import Path
from statistics import mean
import unittest

import numpy as np

from scripts.album_manager_data import validate_words
from scripts.align_lines import indexed_words
from scripts.align_words import keep_recovered_words
from scripts.lyric_estimates import estimate_words, syllable_weight


class WordTimingTests(unittest.TestCase):
    def test_alignment_improves_hand_marked_phrase_entrances(self):
        references = json.loads(Path("tests/lyrics-onsets.json").read_text())
        for song, measured in references.items():
            ref = json.loads(Path(f"public/songs/{song}.json").read_text(encoding="utf8"))
            baseline, improved, displayed = [], [], []
            for cue, landmark in measured.items():
                old = ref["lines"][int(cue)][0]
                first = next((word for word in ref["words"].get(cue, []) if word[0] == 0), None)
                baseline.append(abs(old - landmark))
                improved.append(abs((first[1] if first else old) - landmark))
                displayed_first = first or ref["estimatedWords"].get(cue, [None])[0]
                displayed.append(abs((displayed_first[1] if displayed_first else old) - landmark))
            print(f"{song} n={len(baseline)} MAE {mean(baseline):.3f}s -> {mean(improved):.3f}s")
            self.assertLess(mean(improved), mean(baseline) * .75)
            self.assertLess(mean(displayed), mean(baseline) * .75)

    def test_catalog_has_valid_words_and_persisted_corrections(self):
        catalog = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
        for song in catalog:
            if not song.get("ref"):
                continue
            ref = json.loads(Path("public" + song["ref"]).read_text(encoding="utf8"))
            for row, (_, _, text) in enumerate(ref["lines"]):
                key = str(row)
                aligned = ref.get("words", {}).get(key, [])
                estimated = ref.get("estimatedWords", {}).get(key, [])
                slots = [span[0] for span in aligned + estimated]
                if row in ref.get("vocalOnly", []):
                    self.assertEqual(len(slots), len(set(slots)))
                    self.assertTrue(set(slots) <= {i for i, _ in indexed_words(text)})
                else:
                    self.assertEqual(sorted(slots), list(range(len(text.split()))))
                for _, start, end in estimated:
                    self.assertTrue(0 <= start < end <= song["back"]["duration"])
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


    def test_gap_recovery_preserves_timings_and_rejects_overlaps(self):
        reference = {"lines": [[0, 1, "one two three four"]],
                     "words": {"0": [[1, .25, .5]]}}
        candidates = [[0, 0, .2], [1, .22, .49], [2, .4, .6], [3, .8, 1.1]]
        self.assertEqual(keep_recovered_words(reference, 0, candidates),
                         [[0, 0, .2], [1, .25, .5]])


    def test_estimates_use_mixed_token_weights_and_vocal_energy(self):
        lines = [[0, 2, "Hi שלום melody Hi"]]
        anchors = {"0": [[0, 0, .2], [3, 1.8, 2]]}
        plain = estimate_words(lines, anchors, 2)["0"]
        envelope = np.r_[np.zeros(120), np.ones(80)]
        shaped = estimate_words(lines, anchors, 2, envelope)["0"]
        self.assertGreater(syllable_weight("melody"), syllable_weight("שלום"))
        self.assertEqual((shaped[0][1], shaped[-1][2]), (.2, 1.8))
        self.assertEqual(shaped[0][2], shaped[1][1])
        self.assertGreater(shaped[0][2], plain[0][2])
        self.assertEqual(anchors, {"0": [[0, 0, .2], [3, 1.8, 2]]})

    def test_packed_anchors_keep_a_positive_display_interval(self):
        anchors = {"0": [[1, .1, .5], [3, .5, .9], [4, .9, 1]]}
        spans = estimate_words([[.1, 1, "Hi שלום now next yes last"]], anchors, 1)["0"]
        self.assertEqual([span[0] for span in spans], [0, 2, 5])
        self.assertTrue(all(0 <= a < b <= 1 for _, a, b in spans))
        self.assertEqual(anchors["0"][1], [3, .5, .9])
