"""Offline lyric alignment from singing and Hebrew speech posteriors.

All inference and search use original-clock frames. Only render() maps to
the verified backing clock. No published timings or transcriptions are inputs.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re

import numpy as np
from scipy.ndimage import maximum_filter1d

from .align_lines import indexed_words
from .import_album import RATE

HZ = 50
# Cross-script alternatives for the multilingual singing head. A Hebrew
# consonant is often heard as an Arabic or Latin phone, even within one word.
PHONES = dict(
    א="העaeiouأاعإ", ב="bvب", ג="gجغ", ד="dدض", ה="אעhaeiouهةا", ו="wvuobو",
    ז="zsز", ח="hخحךכ", ט="tتطת", י="iyeيى", כ="ךקkhcكخح", ל="lل", מ="םmم",
    נ="ןnن", ס="sسصש", ע="אaeiouعا", פ="ףfpفب", צ="ץtzsتسص", ק="כckقك",
    ר="rرغ", ש="sشس", ת="טtتط",
)
for final, base in zip("ךםןףץ", "כמנפצ"):
    PHONES[final] = base + PHONES[base]


@dataclass
class Phrase:
    """A lead or parenthetical vocal turn within one unchanged display row."""

    line: int
    optional: bool
    words: list[tuple[int, str]]


@dataclass
class Match:
    """A matched display slot with inclusive first and last acoustic frames."""

    line: int
    slot: int
    first: int
    last: int
    strength: float


def phrases(lines):
    """Keep display indices, separating responses from the surrounding lead."""
    result = []
    for i, text in enumerate(lines):
        words = dict(indexed_words(text))
        inside = False
        tagged = False
        current = None
        for j, token in enumerate(text.split()):
            if "(" in token:
                inside, tagged, current = True, False, None
            if inside and ":" in token:
                tagged = True
            if j in words:
                if current is None:
                    # Glosses and unlabelled echoes can be absent in this mix.
                    optional = inside and not tagged and not text.lstrip().startswith("(")
                    current = Phrase(i, optional, [])
                    result.append(current)
                current.words.append((j, words[j]))
            if ")" in token:
                inside, current = False, None
    return result


def _evidence(singing, vocab, hebrew, alphabet, residual, letters):
    n = min(len(residual) // (RATE // HZ), *map(len, singing), *map(len, hebrew))
    if n < 4:
        raise ValueError("Recording too short / הקלטה קצרה מדי")
    # A probability mixture retains a cue audible in only one view.
    def fuse(pair):
        return np.logaddexp(pair[0][:n], pair[1][:n]) - np.log(2)
    song = fuse(singing)
    speech = fuse(hebrew) if hebrew else None
    voice = 1 - np.exp(song[:, vocab["<blank>"]])
    samples = residual[:n * (RATE // HZ)].reshape(n, -1)
    db = 10 * np.log10(np.mean(samples**2, axis=1) + 1e-10)
    level = np.clip((db - max(-60, np.percentile(db, 92)) + 32) / 20, 0, 1)
    active = (maximum_filter1d(voice, 9) > .28) & (maximum_filter1d(level, 7) > .18)
    scores = {}
    for c in letters:
        native = song[:, vocab.get(c, vocab["<unk>"])]
        if c in PHONES:
            other = song[:, [vocab[d] for d in PHONES[c] if d in vocab]].max(1)
            support = np.maximum(native + .6, other)
            peak = speech[:, alphabet[c]]
            for d in PHONES[c]:
                if d in alphabet:
                    peak = np.maximum(peak, speech[:, alphabet[d]] - 1.25)
            # XLS-R has narrow peaks. Cap its bonus so one confident phone
            # cannot drag an entire repetition to the wrong chorus.
            bonus = np.clip((maximum_filter1d(peak, 3) + 6) * .65, 0, 4)
            cost = np.clip((support + 4) * 1.15, -1.3, 4.8) + bonus - 2.3
        else:
            cost = np.clip((native + 4) * 1.7, -1.6, 6) - 2.2
        scores[c] = np.where(active, cost + .6 * level + .4 * voice, -np.inf)
    return scores, active, level, voice


def _advance(best, penalty, positions, cramped):
    """Best preceding emission strictly before each frame, in linear time."""
    prior = best + penalty
    peak = np.maximum.accumulate(prior)
    source = np.maximum.accumulate(np.where(prior == peak, positions, 0))
    # Distances >=3 frames share a linear wait cost. Shorter transitions
    # remain legal for fast speech, but discourage packing whole words
    # into just a few frames of unrelated singing.
    score = np.roll(peak, 3)
    score[:3] = -np.inf
    source = np.roll(source, 3)
    for distance, fee in ((2, .48), (1, 1.5)):
        option = np.roll(prior, distance) - fee * cramped
        option[:distance] = -np.inf
        source = np.where(option > score, positions - distance, source)
        score = np.maximum(score, option)
    return score - penalty, source


def decode_phrases(groups, scores, active):
    """Find one ordered path with optional phrase deletions and free rests.

    Each character earns evidence once. Waiting across a rest is free between
    phrases and forbidden inside a word. Deletion consumes no audio.
    """
    n = len(active)
    positions = np.arange(n, dtype=np.int32)
    # Prefix costs through the frame before the next emission.
    def waits(vocal, quiet):
        return np.r_[0., np.cumsum(np.where(active[:-1], vocal, quiet))]
    phrase, word, letter = waits(.01, 0), waits(.036, .15), waits(.054, 2)
    # Break in-word paths at long holes, even when the same letter is
    # strongly supported on both sides.
    letter += np.cumsum(~maximum_filter1d(active, 15)) * 1000.
    best = np.zeros(n)
    empty = 0.
    history = []
    for group in groups:
        before = best
        path = []
        for k, (slot, token) in enumerate(group.words):
            steps = []
            for m, c in enumerate(token):
                penalty = letter if m else word if k else phrase
                candidate, previous = _advance(best, penalty, positions, 1 if m else 1.7)
                if not k and not m:
                    # A lyric can start at frame zero. Track a separate empty
                    # prefix so two short turns cannot both consume that frame.
                    previous[:3] = np.where(candidate[:3] < empty, -1, previous[:3])
                    candidate[:3] = np.maximum(candidate[:3], empty)
                best = candidate + scores[c]
                steps.append(previous)
            path.append((slot, token, steps))
        count = sum(len(token) for _, token in group.words)
        # A short answer may have only one audible consonant. A missing
        # long passage must not displace well-supported neighboring turns.
        fee = count * (1.35 if group.optional else .55 if count > 16 else -.92)
        skip = before + fee
        empty += fee
        history.append((group, path, best > skip))
        best = np.maximum(best, skip)

    t = int(best.argmax())
    matches = []
    for group, path, taken in reversed(history):
        if t < 0:
            break
        if not taken[t]:
            continue
        for slot, token, steps in reversed(path):
            last = t
            strength = 0.
            for c, prev in reversed(list(zip(token, steps))):
                strength += scores[c][t]
                first = t
                t = prev[t]
            matches.append(Match(group.line, slot, int(first), int(last), float(strength / len(token))))
    return matches[::-1]


def _runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def _repeat_tail(groups, matches, strong):
    # An ellipsis after a single repeated syllable can cover many performances
    # of the refrain. Use the first separate vocal burst after the lead.
    tail = groups[-1]
    if len(tail.words) < 4 or len({w for _, w in tail.words}) != 1:
        return
    row = [m for m in matches if m.line == tail.line]
    if len(row) != len(tail.words) or len(row) == len(matches):
        return
    left = matches[-len(row)-1].last
    for a, b in _runs(maximum_filter1d(strong, 5)):
        if left + 5 < a <= row[0].first and b - a > 5 * len(row):
            a += 2
            bounds = np.linspace(a, b, len(row)+1).astype(int)
            for m, start, end in zip(row, bounds, bounds[1:]):
                m.first, m.last, m.strength = int(start), int(end)-1, 0.
            break


def _sustains(lines, matches, bursts):
    # A spelling such as "ahhhhh" can score entirely on the previous
    # vowel. A fresh long note after a rest is a stronger boundary.
    for k, m in enumerate(matches[:-1]):
        text = lines[m.line].split()[m.slot]
        nxt = matches[k+1]
        if not re.search(r"([a-zA-Zא-ת])\1{3,}", text) or m.line == nxt.line:
            continue
        for a, b in bursts:
            if m.first < a < m.first+75 and b-a > 50 and a <= nxt.first+4:
                if nxt.first < a+10 and k+2 < len(matches):
                    second = matches[k+2]
                    if second.line == nxt.line and second.first > a+50:
                        nxt.first = nxt.last = second.first-8
                        nxt.strength = 0.
                if nxt.first > a+20:
                    m.first, m.last, m.strength = a, a+15, 0.
                break


def _boundaries(lines, matches, level, voice, active):
    strong = (level > .45) & (maximum_filter1d(voice, 11) > .25)
    bursts = [(int(a), int(b)) for a, b in _runs(maximum_filter1d(strong, 4)) if b-a >= 5]
    _sustains(lines, matches, bursts)
    starts = []
    for k, m in enumerate(matches):
        prev = matches[k-1] if k else None
        left = prev.last+1 if prev else 0
        new_line = not prev or prev.line != m.line
        start = max(left, m.first-2)
        # At an isolated phrase attack, include a weak initial syllable
        # even when only the following consonant was recognized.
        nearby = [a for a, b in bursts if left <= a <= m.first+4 and b > m.first-3]
        if nearby and nearby[-1] >= m.first-12:
            start = nearby[-1]+1
            if new_line:
                earlier = [a for a, b in bursts if max(left+4, m.first-36) <= a < nearby[-1]
                           and b-a >= 9 and 0 < start-b <= 15]
                if earlier:
                    start = earlier[-1]+1
        elif new_line:
            # Under continuous bleed there may be no energy trough. Use a
            # clear nonblank attack after a sustained blank interval.
            low = max(left, m.first-15)
            attacks = np.flatnonzero(voice[low:m.first] > .5)
            if len(attacks) and attacks[0] >= 4 and voice[low:low+attacks[0]].max() < .1:
                start = low + int(attacks[0])
        # A quiet-to-loud entrance can overlap an unsupported tail from
        # the preceding speaker. Keep the tail on screen during the reply.
        if (prev and new_line and prev.strength < 1 and m.last-m.first < 6
                and ":" in lines[m.line] and 12 <= m.first-prev.first <= 35):
            rise = np.flatnonzero(level[prev.first:m.first] > .95)
            if len(rise) and rise[0] < 9:
                start = max(starts[-1]+1, prev.first+int(rise[0]))
        starts.append(min(start, m.last))
    for k, m in enumerate(matches):
        limit = starts[k+1] if k+1 < len(matches) else len(active)
        end = min(limit, max(starts[k]+1, m.last+1))
        # Extend a held vowel to its release but stop at the first sustained
        # pause. Do not assign a long interlude to the last token.
        while end < limit and active[end] and strong[end:min(end+6, limit)].any():
            end += 1
        if limit-end <= 5 and k+1 < len(matches):
            end = limit
        yield m, starts[k], end


def _unison(groups, spans):
    # A named second singer can double the lead with a pronoun change.
    # Require a multiword near-copy and an absent sequential response.
    by_slot = {(m.line, m.slot): (a, b) for m, a, b in spans}
    for lead, reply in zip(groups, groups[1:]):
        n = len(reply.words)
        if lead.line != reply.line or reply.optional or n < 3 or n > len(lead.words):
            continue
        suffix = lead.words[-n:]
        if any((reply.line, j) in by_slot for j, _ in reply.words):
            continue
        if not all((lead.line, j) in by_slot for j, _ in suffix):
            continue
        similarity = [SequenceMatcher(None, x, y).ratio() for (_, x), (_, y) in zip(suffix, reply.words)]
        if min(similarity) >= .65 and sum(similarity)/n >= .9:
            for (j, _), (k, _) in zip(suffix, reply.words):
                a, b = by_slot[lead.line, j]
                spans.append((Match(reply.line, k, a, b-1, 0.), a, b))


def _overlapping_chorus(lines, groups, spans, scores, active, level, voice):
    """Retry skipped turns on a second voice when a chorus repeats at the same tempo.

    Three consecutive matching lines predict a narrow search interval. The
    second pass still has to find the supplied sounds there. It may overlap
    another singer but never copies the earlier chorus's word timings.
    """
    windows = {}
    for m, a, b in spans:
        start, end = windows.get(m.line, (a, b))
        windows[m.line] = min(a, start), max(b, end)
    extra = []
    for i in range(3, len(lines)):
        if i in windows or any(k not in windows for k in range(i-3, i)):
            continue
        for j in range(i-4, 2, -1):
            if lines[j-3:j+1] != lines[i-3:i+1] or any(k not in windows for k in range(j-3, j+1)):
                continue
            shifts = [windows[i-k][0]-windows[j-k][0] for k in (1, 2, 3)]
            if max(shifts)-min(shifts) > 10:
                continue
            shift = sorted(shifts)[1]
            for k in range(min(i-j, len(lines)-i)):
                if i+k in windows or j+k not in windows or lines[i+k] != lines[j+k]:
                    break
                a, b = windows[j+k]
                lo, hi = max(0, a+shift-6), min(len(active), b+shift+6)
                if hi-lo < 4:
                    break
                turns = [g for g in groups if g.line == i+k]
                retry = decode_phrases(turns, {c: v[lo:hi] for c, v in scores.items()}, active[lo:hi])
                if not retry or np.mean([m.strength for m in retry]) < 1.4:
                    break
                for m, u, v in _boundaries(lines, retry, level[lo:hi], voice[lo:hi], active[lo:hi]):
                    m.strength = 0.
                    extra.append((m, lo+u, lo+v))
            break
    return extra


def render(lines, spans, offset, duration):
    """Map original frames once to backing seconds, retaining all source rows.

    A vocalOnly row never interpolates a missing slot. A wholly unsupported
    row has an empty interval at the previous cut and remains editable.
    """
    cues, anchors, estimates, edges = [], {}, {}, {}
    by_row = [[] for _ in lines]
    for match, a, b in spans:
        raw_start, raw_end = round(a/HZ - offset, 3), round(b/HZ - offset, 3)
        start, end = max(0., raw_start), min(duration, raw_end)
        if raw_start < 0 or raw_end > duration:
            edges.setdefault(str(match.line), []).append([match.slot, raw_start, raw_end])
        if start < end:
            by_row[match.line].append([match.slot, start, end])
            table = anchors if match.strength >= 2 else estimates
            table.setdefault(str(match.line), []).append([match.slot, start, end])
    last = 0.
    for text, row in zip(lines, by_row):
        start = row[0][1] if row else last
        last = max((entry[2] for entry in row), default=last)
        cues.append([start, last, text])
    result = dict(lines=cues, words=anchors, estimatedWords=estimates, vocalOnly=list(range(len(lines))))
    if edges:
        result["previewWords"] = edges
    return result


def synchronize(lines, singing, vocab, hebrew, alphabet, residual, offset, duration):
    """Align verbatim strings using paired 50 Hz log-probabilities and 16 kHz audio."""
    groups = phrases(lines)
    letters = set(c for g in groups for _, word in g.words for c in word)
    scores, active, level, voice = _evidence(singing, vocab, hebrew, alphabet, residual, letters)
    matches = decode_phrases(groups, scores, active)
    if groups:
        _repeat_tail(groups, matches, (level > .45) & active)
    spans = list(_boundaries(lines, matches, level, voice, active))
    _unison(groups, spans)
    result = render(lines, spans, offset, duration)
    # Keep the serialized line cuts ordered. Overlaid turns use independent
    # word spans, as with legacy overlapping tails in the player.
    for m, a, b in _overlapping_chorus(lines, groups, spans, scores, active, level, voice):
        start, end = round(a/HZ-offset, 3), round(b/HZ-offset, 3)
        if 0 <= start < end <= duration:
            result["estimatedWords"].setdefault(str(m.line), []).append([m.slot, start, end])
    return result

