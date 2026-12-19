"""Line proposals retain supplied text and abstain without evidence or an offset."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from scripts.align_lines import align_lyrics, lexical_tokens
from scripts.align_ctc import ctc_path, review_proposals


class AlignmentTests(TestCase):
    def test_speakers_repetition_and_unverified_offset(self):
        class Model:
            def transcribe(self, *_args, **_kwargs):
                words = [SimpleNamespace(word=w, start=i + 1, end=i + 1.4)
                         for i, w in enumerate(['שלום', 'עולם', 'שלום', 'עולם'])]
                return [SimpleNamespace(words=words)], None

        class Aligner:
            model = Model()
            def candidate(self, _samples, a, _b, words, _lang):
                return [(a + .65 + i, a + 1.05 + i, .9) for i in range(len(words))]
            def align(self, *_args):
                return {'0': [[0, 1, 1.4]]}

        class File:
            def read_bytes(self):
                return b''

        cues = [[None, None, 'דובר: שלום עולם!'], [None, None, 'שלום עולם!'],
                [None, None, 'missing lyrics']]
        with patch('scripts.align_lines.decode', return_value=np.zeros(16000 * 12)):
            result = align_lyrics(Aligner(), File(), File(), 0, cues)
            unknown = align_lyrics(Aligner(), File(), File(), None, cues)
        self.assertEqual([row[2] for row in result['lines']], [row[2] for row in cues])
        self.assertEqual((result['matched'], result['unmatched']), (2, 1))
        self.assertEqual(unknown['matched'], 0)
        self.assertIsNotNone(unknown['review'][0]['originalProposal'])
        self.assertEqual(lexical_tokens('דובר: שלום World!'), ['שלום', 'World!'])
        cues[0][:2] = [0.25, 0.75]
        with patch('scripts.align_lines.decode', return_value=np.zeros(16000 * 12)):
            saved = align_lyrics(Aligner(), File(), File(), 0, cues)
        self.assertEqual(saved['lines'][0][:2], [0.25, 0.75])

    def test_ctc_repeated_letters_need_an_intervening_blank(self):
        emissions = np.log([[.1, .9], [.9, .1], [.1, .9]])
        self.assertEqual([(start, end) for start, end, _ in ctc_path(emissions, [1, 1], 0)],
                         [(0, 1), (2, 3)])
        self.assertEqual(ctc_path(emissions[:2], [1, 1], 0), [])

    def test_ctc_review_preserves_source_and_word_indices(self):
        cues = [[None, None, 'דובר:  שלום עולם!  '], [3, 4, 'Reviewed']]
        proposals = {0: {'span': [1.25, 2.55], 'words': [[0, 1.25, 1.8], [1, 1.9, 2.55]]}}
        result = review_proposals(cues, proposals, 5, .25, 4.75)
        self.assertEqual(result['lines'], [[1, 2.3, cues[0][2]], cues[1]])
        self.assertEqual(result['words'], {'0': [[1, 1, 1.55], [2, 1.65, 2.3]]})
        original = review_proposals(cues, proposals, 5, None, None)
        self.assertEqual(original['lines'], cues)
        self.assertEqual(original['review'][0]['originalProposal'], [1.25, 2.55])
        self.assertEqual(original['words'], {})
        conflicting = review_proposals(cues, proposals, 5, 1.5, 3.5)
        self.assertEqual(conflicting['lines'], cues)
