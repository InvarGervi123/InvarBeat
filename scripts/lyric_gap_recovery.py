"""Bounded lyric alignment that uses existing timings as anchors."""

from collections import Counter
from copy import deepcopy
from itertools import groupby
from statistics import mean

from .align_lines import clean, indexed_words
from .align_words import merge_word_gaps
from .lyric_estimates import estimate_words

WINDOW_SECONDS = 24
LOCAL_SEARCH_SECONDS = 45


def _fitted_words(model, frames, words, start, end, offset, *, local_search=False):
    """Force the exact supplied sequence independently in both audio views."""
    if not 0 < end - start <= (LOCAL_SEARCH_SECONDS if local_search else WINDOW_SECONDS):
        return None, "window outside supported duration"
    if not words or any(c not in model.vocab for word in words for c in word):
        return None, "characters outside the CTC vocabulary"
    (left, left_margin), (right, right_margin) = (
        model.align(view, words, start + offset, end + offset, constrained=True, free_edges=local_search)
        for view in frames
    )
    if len(left) != len(words) or len(right) != len(words):
        return None, "infeasible CTC placement"
    # The total margin must exceed the likelihood ratio required of two 2.3-nat
    # fits. Each view must favor the candidate and locate the same first edge.
    if (min(left_margin, right_margin) < .25 or left_margin + right_margin < 4.6
            or abs(left[0][0] - right[0][0]) > .14):
        return None, "ambiguous CTC placement"
    pairs = list(zip(left, right))
    scores = [min(a[2], b[2]) for a, b in pairs]
    if mean(scores) < .18:
        return None, "weak acoustic support"
    supported = {}
    for i, ((a, b, p, letters_a), (c, d, q, letters_b)) in enumerate(pairs):
        agreed_letters = sum(max(g, h) >= .20 and abs(u - x) <= .12 and abs(v - y) <= .16
                             for (u, v, g), (x, y, h) in zip(letters_a, letters_b))
        if (abs(a - c) <= .14 and abs(b - d) <= .22 and min(b - a, d - c) >= .039
                and min(p, q) >= .15 and max(p, q) >= .28 and agreed_letters * 3 >= 2 * len(letters_a)):
            begin, stop = float(round((a + c) / 2 - offset, 3)), float(round((b + d) / 2 - offset, 3))
            if start <= begin < stop <= end:
                supported[i] = (begin, stop)
    return supported, "insufficient matching acoustic boundaries"


def _word_slots(supported, slots, cursor=0):
    """Map acoustic results back to the supplied whitespace token positions."""
    return [[slot, *supported[cursor + j]] for j, (slot, _) in enumerate(slots)
            if supported and cursor + j in supported]


def _supports_line(row, slots):
    """Require corroboration at both ends and across most of the line."""
    return (row and row[0][0] == slots[0][0] and row[-1][0] == slots[-1][0]
            and len(row) * 3 >= 2 * len(slots) and sum(len(word) for _, word in slots) >= 3)


def _nonconflicting(candidates, fixed):
    """Reject competing or out-of-order placements instead of guessing an ordering."""
    def ordered(i, row, j, other):
        if j < i:
            return other[-1][2] <= row[0][1]
        return row[-1][2] <= other[0][1]

    return {i: row for i, row in candidates.items()
            if all(ordered(i, row, j, other) for j, other in fixed.items())
            and all(ordered(i, row, j, other) for j, other in candidates.items() if i != j)}


def _missing_runs(items, known):
    """Yield contiguous lexical slots absent from the known timings."""
    for missing, run in groupby(enumerate(items), lambda pair: pair[1][0] not in known):
        if missing:
            region = list(run)
            yield region[0][0], region[-1][0] + 1


def recover_gaps(model, frames, seed, offset, duration, *, retained_words=None):
    """Augment a review report using dual-view CTC and preserve every existing interval.

    Lines and acoustic word proposals use the backing clock. Display estimates
    are separate and only fill small interior gaps between timed lexical words.
    """
    result = deepcopy(seed)
    lines, review = result["lines"], result["review"]
    words = result["words"]
    retained = result["retainedWords"] = deepcopy(retained_words or {})
    new_words = result["recoveredWords"] = {}
    partial_words = result["partialWords"] = {}
    if offset is None:
        return result
    for cue, row in retained.items():
        words[cue] = merge_word_gaps(row, words.get(cue, []))
    lyrics = [[(i, clean(word)) for i, word in indexed_words(line[2])] for line in lines]
    stable = {i for i, (a, b, _) in enumerate(lines) if a is not None and b is not None
              and (words.get(str(i)) or review[i]["reason"] == "existing timing retained")}
    recovered = Counter()
    for missing, run in groupby(range(len(lines)), lambda i: lines[i][:2] == [None, None]):
        if not missing:
            continue
        indexes = list(run)
        first, last = indexes[0], indexes[-1]
        begin, end = first - 1, last + 1
        reason = "missing reliable neighboring line anchors"
        supported = None
        if begin in stable and end in stable:
            target = [word for i in indexes for _, word in lyrics[i]]
            supported, reason = _fitted_words(model, frames, target, lines[begin][1], lines[end][0], offset)
        cursor = 0
        accepted, failed, partial = {}, {}, {}
        for i in indexes:
            slots = lyrics[i]
            row = _word_slots(supported, slots, cursor)
            cursor += len(slots)
            if _supports_line(row, slots):
                accepted[i] = row
            else:
                failed[i] = reason
                if len(row) >= 2:
                    partial[i] = row
        local = {}
        if begin in stable and end in stable:
            for i in failed:
                # Existing placements bound retries, but never act as acoustics for the target.
                a = next((accepted[j][-1][2] for j in reversed(indexes) if j < i and j in accepted), lines[begin][1])
                b = next((accepted[j][0][1] for j in indexes if j > i and j in accepted), lines[end][0])
                evidence, failed[i] = _fitted_words(model, frames, [word for _, word in lyrics[i]],
                                                   a, b, offset, local_search=True)
                row = _word_slots(evidence, lyrics[i])
                if _supports_line(row, lyrics[i]):
                    local[i] = row
                    failed[i] = "competing or out-of-order local placements"
                elif len(row) >= 2 and i not in partial:
                    partial[i] = row
        for i, row in _nonconflicting(local, accepted).items():
            accepted[i] = row
            failed.pop(i)
        for i, cause in failed.items():
            review[i]["gapRecovery"] = cause
            recovered[cause] += 1
        partial_words.update({str(i): row for i, row in
                              _nonconflicting({i: row for i, row in partial.items() if i in failed}, accepted).items()})
        for i, row in accepted.items():
            a, b = row[0][1], row[-1][2]
            lines[i][:2] = [a, b]
            words[str(i)] = row
            new_words[str(i)] = list(row)
            review[i].update(reason="bounded CTC proposal; review required", gapRecovery="bounded CTC",
                             originalProposal=[round(a + offset, 3), round(b + offset, 3)],
                             originalWords=[[j, round(x + offset, 3), round(y + offset, 3)] for j, x, y in row])
            recovered["recovered lines"] += 1
            recovered["recovered words"] += len(row)

    for i, (start, end, _) in enumerate(lines):
        if start is None or end is None:
            continue
        key = str(i)
        slots = lyrics[i]
        known = {row[0]: row for row in words.get(key, [])}
        for lo, hi in _missing_runs(slots, known):
            a = known[slots[lo - 1][0]][2] if lo else start
            b = known[slots[hi][0]][1] if hi < len(slots) else end
            found, _ = _fitted_words(model, frames, [word for _, word in slots[lo:hi]], a, b, offset)
            fixed = {j: [[j, x, y]] for j, (x, y) in (found or {}).items()}
            local = {}
            for relative, (slot, word) in enumerate(slots[lo:hi]):
                if relative in fixed or len(word) < 3:
                    continue
                left = next((fixed[j][0][2] for j in range(relative - 1, -1, -1) if j in fixed), a)
                right = next((fixed[j][0][1] for j in range(relative + 1, hi - lo) if j in fixed), b)
                fitted, _ = _fitted_words(model, frames, [word], left, right, offset, local_search=True)
                if fitted and 0 in fitted:
                    local[relative] = [[relative, *fitted[0]]]
            for relative, ((_, x, y),) in (fixed | _nonconflicting(local, fixed)).items():
                slot, word = slots[lo + relative]
                if len(word) == 1:
                    continue
                known[slot] = [slot, x, y]
                new_words.setdefault(key, []).append([slot, x, y])
                recovered["recovered words"] += 1
        if known:
            words[key] = sorted(known.values())

    estimates = estimate_words(lines, words, duration)
    result["estimatedWords"] = {}
    for key, row in estimates.items():
        known = {word[0]: word for word in words.get(key, [])}
        slots = lyrics[int(key)]
        by_slot = {j: [j, a, b] for j, a, b in row}
        display = []
        for lo, hi in _missing_runs(slots, known):
            if lo == 0 or hi == len(slots):
                continue
            a = known[slots[lo - 1][0]][2]
            b = known[slots[hi][0]][1]
            if .08 * (hi - lo) <= b - a <= .8 * (hi - lo):
                display.extend(by_slot[j] for j, _ in slots[lo:hi] if j in by_slot
                               and a <= by_slot[j][1] < by_slot[j][2] <= b)
        if display:
            result["estimatedWords"][key] = display
    result["matched"] = sum(a is not None and b is not None for a, b, _ in lines)
    result["unmatched"] = len(lines) - result["matched"]
    result["gapRecovery"] = dict(recovered)
    for row in new_words.values():
        row.sort()
    return result
