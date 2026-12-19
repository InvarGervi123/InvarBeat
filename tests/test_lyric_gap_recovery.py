"""Bounded proposals preserve anchors and keep estimates out of acoustic timings."""

from unittest import TestCase

from scripts.lyric_gap_recovery import recover_gaps


class GapTests(TestCase):
    def test_two_anchors_bound_the_supplied_sequence(self):
        class Model:
            vocab = set("שלוםע")

            def align(self, frames, words, a, b, *, constrained, free_edges):
                calls.append((words, a, b, constrained))
                return ([[x, y, .8, [(x, y, .8)] * len(word)]
                         for (x, y), word in zip([(1.5, 1.8), (2.0, 2.5)], words)], 3)

        calls = []
        seed = {"lines": [[0, 1, "שלום"], [None, None, "שלום עולם"], [3, 4, "שלום"]],
                "review": [{"reason": "existing timing retained"} for _ in range(3)], "words": {}}
        outcome = recover_gaps(Model(), [None, None], seed, .25, 4)
        self.assertEqual(calls[0], (["שלום", "עולם"], 1.25, 3.25, True))
        self.assertEqual(outcome["lines"][1], [1.25, 2.25, "שלום עולם"])
        self.assertEqual(outcome["recoveredWords"]["1"], [[0, 1.25, 1.55], [1, 1.75, 2.25]])
        self.assertEqual(outcome["lines"][::2], seed["lines"][::2])
        self.assertEqual(seed["lines"][1][:2], [None, None])

    def test_weak_audio_stays_an_estimate_inside_word_anchors(self):
        class Model:
            vocab = set("שלוםע")

            def align(self, *_args, **_kwargs):
                return [], 0

        seed = {"lines": [[0, 1, "שלום עולם שלום"], [None, None, "עולם"]],
                "review": [{"reason": "existing timing retained"}, {"reason": "unmatched"}],
                "words": {"0": [[0, 0, .2], [2, .7, 1]]}}
        outcome = recover_gaps(Model(), [None, None], seed, 0, 2)
        self.assertEqual(outcome["estimatedWords"], {"0": [[1, .2, .7]]})
        self.assertEqual(outcome["words"], seed["words"])
        self.assertEqual(outcome["recoveredWords"], {})
        self.assertIsNone(outcome["lines"][1][0])
