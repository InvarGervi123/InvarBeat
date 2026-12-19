"""Regression checks for ordered alignment and speaker-tag parsing."""

from unittest import TestCase

import numpy as np

from scripts.align_global import Turn, decode_sequence, lyric_turns


class GlobalAlignmentTests(TestCase):
    def test_missing_turn_leaves_repetitions_in_order(self):
        vocab = {"א": 1, "ב": 2, "ג": 3}
        turns = [Turn(0, None, ((0, "א"),)), Turn(1, None, ((0, "גג"),)),
                 Turn(2, None, ((0, "א"),))]
        scores = np.full((9, 4), -15., dtype=np.float32)
        scores[np.arange(9), [0, 1, 0, 0, 2, 0, 0, 1, 0]] = 0
        result = decode_sequence(scores, np.ones(9), turns, vocab, 0, .02, {})
        self.assertEqual(set(result), {0, 2})
        self.assertAlmostEqual(result[0][0][1], .02)
        self.assertAlmostEqual(result[2][0][1], .14)

    def test_parses_speaker_tags_inside_a_line_without_changing_slots(self):
        lines = [[None, None, "גברת מייברי: שלום (תלמידים: שלום) שוב"],
                 [None, None, "לה לה"]]
        self.assertEqual(lyric_turns(lines), [
            Turn(0, "גברת מייברי", ((2, "שלום"),)),
            Turn(0, "תלמידים", ((4, "שלום"),)),
            Turn(0, "גברת מייברי", ((5, "שוב"),)),
            Turn(1, "גברת מייברי", ((0, "לה"), (1, "לה"))),
        ])
