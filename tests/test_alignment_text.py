import unittest

from scripts.align_lines import indexed_words


class AlignmentTextTests(unittest.TestCase):
    def test_speaker_and_backing_voice_keep_original_slots(self):
        text = 'תמי: אז תענו! (תלמידים: דאס יא!)'
        self.assertEqual(indexed_words(text), [(1, 'אז'), (2, 'תענו'), (4, 'דאס'), (5, 'יא')])

    def test_multiword_label_directions_and_repetition(self):
        text = 'גברת מייברי: לה לה [הפסקה] (music) (הו הו)'
        self.assertEqual(indexed_words(text), [(2, 'לה'), (3, 'לה'), (6, 'הו'), (7, 'הו')])
