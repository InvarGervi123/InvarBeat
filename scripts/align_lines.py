"""Stage uncertain line timings from supplied text and the original recording.

Recognition supplies candidate windows only; forced alignment always receives the
maintainer's text. Unmatched lines remain untimed and every proposal needs review.
"""
from difflib import SequenceMatcher
import re
from unicodedata import normalize

from .import_album import RATE, decode


def clean(token):
    """Normalize only for matching; never alter the lyric stored in the draft."""
    return ''.join(c for c in normalize("NFKC", token).casefold() if c.isalnum())


def indexed_words(text):
    """Return normalized sung tokens mapped to unchanged display-word indices.

    Speaker labels at the start of a line or parenthetical turn and explicit
    non-vocal directions are excluded. Parentheses alone do not imply silence:
    backing vocals and repeated sung words remain alignment input.
    """
    masked = list(text)
    patterns = (
        r'(?:^|(?<=\())\s*[\w\u0590-\u05ff]+(?:\s+[\w\u0590-\u05ff]+){0,2}:\s*',
        r'\[(?:instrumental|music|solo|pause|break|אינסטרומנטלי|מוזיקה|סולו|הפסקה)\]',
        r'\((?:instrumental|music|solo|pause|break|אינסטרומנטלי|מוזיקה|סולו|הפסקה)\)',
    )
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            masked[match.start():match.end()] = ' ' * (match.end() - match.start())
    normalized = ''.join(masked)
    return [(i, word) for i, match in enumerate(re.finditer(r'\S+', text))
            if (word := clean(normalized[match.start():match.end()]))]


def lexical_tokens(text):
    """Exclude a leading speaker label from acoustic matching, retaining its text."""
    return [word for _, word in indexed_words(text)]


def align_lyrics(aligner, original, backing, offset, cues):
    """Return review-only timings on the backing clock, or no cues without an offset.

    Result contains exact input lines, sparse word timings, counts and a per-line
    review report. The recognition transcript is never used as published lyrics.
    """
    samples = decode(original.read_bytes())
    text = ' '.join(line[2] for line in cues)
    language = 'he' if len(re.findall(r'[\u0590-\u05ff]', text)) > len(re.findall(r'[A-Za-z]', text)) else 'en'
    segments, _ = aligner.model.transcribe(samples, word_timestamps=True,
                                           language=language,
                                           condition_on_previous_text=False,
                                           beam_size=3, temperature=0)
    heard = [(clean(word.word), float(word.start), float(word.end))
             for segment in segments for word in (segment.words or []) if clean(word.word)]
    written, owners, original_words = [], [], []
    for row, (_, _, text) in enumerate(cues):
        words = lexical_tokens(text)
        original_words.append(words)
        for word in words:
            written.append(clean(word))
            owners.append(row)
    matches = [[] for _ in cues]
    matcher = SequenceMatcher(None, written, [word[0] for word in heard], autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for i in range(size):
            matches[owners[a+i]].append(heard[b+i])
    output, report = [], []
    previous = 0.0
    duration = len(samples) / RATE
    back_duration = len(decode(backing.read_bytes())) / RATE if backing else duration
    for index, (saved_start, saved_end, text) in enumerate(cues):
        if saved_start is not None and saved_end is not None:
            output.append([saved_start, saved_end, text])
            previous = saved_end
            report.append({'line': index, 'reason': 'existing timing retained; review required',
                           'originalProposal': None, 'matchedTokens': len(matches[index]),
                           'tokens': len(original_words[index])})
            continue
        words, hits = original_words[index], matches[index]
        proposal = None
        reason = 'insufficient transcript agreement'
        if (len(hits) >= 2 and len(hits) / max(1, len(words)) >= .5
                and hits[-1][2] - hits[0][1] <= 25):
            reason = 'forced alignment confidence or boundaries need review'
            start, end = max(0, hits[0][1] - .65), min(duration, hits[-1][2] + .65)
            he = len(re.findall(r'[\u0590-\u05ff]', text))
            en = len(re.findall(r'[A-Za-z]', text))
            forced = aligner.candidate(samples, start, end, words, 'he' if he > en else 'en')
            if (len(forced) == len(words) and forced and
                    all(p >= .18 and y > x for x, y, p in forced)):
                a, b = forced[0][0], forced[-1][1]
                if abs(a - hits[0][1]) <= 1 and abs(b - hits[-1][2]) <= 1 and a < b:
                    proposal = [round(a, 3), round(b, 3)]
                    reason = 'automated proposal; review required'
        if proposal is not None and offset is not None:
            a, b = round(max(0, proposal[0] - offset), 3), round(min(back_duration, proposal[1] - offset), 3)
            next_start = next((line[0] for line in cues[index + 1:] if line[0] is not None), back_duration)
            if previous <= a < b <= next_start:
                output.append([a, b, text])
                previous = b
            else:
                output.append([None, None, text])
                reason = 'overlapping or out-of-range proposal'
        else:
            output.append([None, None, text])
            if proposal is not None:
                reason = 'original-clock proposal only; pair offset is unverified'
        report.append({'line': index, 'reason': reason, 'originalProposal': proposal,
                       'matchedTokens': len(hits), 'tokens': len(words)})
    words = {}
    valid = [(i, line) for i, line in enumerate(output) if line[0] is not None]
    if valid and backing is not None and offset is not None:
        reference = {'offset': offset, 'lines': [line for _, line in valid]}
        aligned = aligner.align(original, backing, reference)
        words = {str(valid[int(i)][0]): spans for i, spans in aligned.items()}
    count = len(valid)
    return {'lines': output, 'words': words, 'matched': count,
            'unmatched': len(output) - count, 'review': report}
