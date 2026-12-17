"""Complete sparse word spans on the backing clock without modifying anchors."""

import re
import numpy as np

FRAME_SECONDS = 0.01


def syllable_weight(token):
    """Approximate duration from vowel groups or Hebrew letters when unpointed."""
    hebrew = re.findall(r"[\u05d0-\u05ea]", token)
    latin = re.sub(r"[^a-z]", "", token.lower())
    vowels = len(re.findall(r"[aeiouy]+", latin))
    if vowels > 1 and latin.endswith("e") and not latin.endswith(("le", "ee")):
        vowels -= 1
    pointed = len(re.findall(r"[\u05b1-\u05bb\u05c7]", token))
    return max(0.5, (pointed or len(hebrew) / 2.5) + max(int(bool(latin)), vowels))


def estimate_words(lines, anchors, duration, envelope=None):
    """Partition missing runs with syllable weights and a bounded vocal-energy prior.

    The acoustic prior shifts internal boundaries toward regions with vocal energy.
    Blending its cumulative distribution with linear time keeps every token's
    interval positive in silence and limits drift from the duration prior.
    """
    estimates = {}
    for row, (start, end, text) in enumerate(lines):
        if start is None or end is None or not 0 <= start < min(end, duration):
            continue
        end = min(end, duration)
        tokens = text.split()
        known = {span[0]: span for span in anchors.get(str(row), anchors.get(row, []))}
        missing = []
        indexes = [-1, *sorted(known), len(tokens)]
        for left, right in zip(indexes, indexes[1:]):
            if right <= left + 1:
                continue
            a = known[left][2] if left in known else start
            b = known[right][1] if right in known else end
            # A packed gap has no room at the published boundaries. Borrow a
            # short visual interval without shifting either trusted boundary.
            if b - a < 0.04:
                if left in known:
                    _, prior_start, prior_end, *_ = known[left]
                    a = prior_end - min(0.18, (prior_end - prior_start) * 0.45)
                    b = max(b, prior_end)
                elif right in known:
                    _, next_start, next_end, *_ = known[right]
                    a = next_start
                    b = next_start + min(0.18, (next_end - next_start) * 0.45)
            a = min(a, duration)
            b = min(b, duration)
            weights = np.cumsum([0, *map(syllable_weight, tokens[left + 1:right])])
            fractions = weights / weights[-1]
            times = a + (b - a) * fractions
            if envelope is not None and b - a >= 0.06:
                edges = np.linspace(a, b, max(3, int((b - a) / FRAME_SECONDS) + 1))
                midpoint = (edges[1:] + edges[:-1]) / 2
                strength = envelope[np.minimum((midpoint / FRAME_SECONDS).astype(int), len(envelope) - 1)]
                scale = np.percentile(strength, 90)
                if scale > 1e-5:
                    mass = np.cumsum(np.concatenate(([0], np.minimum(strength / scale, 1))))
                    linear = np.linspace(0, 1, len(edges))
                    if mass[-1] > 0:
                        times = np.interp(fractions, 0.65 * linear + 0.35 * mass / mass[-1], edges)
            # Compact the published JSON without collapsing very short intervals.
            compact = np.round(times, 6)
            if np.all(np.diff(compact) > 0):
                times = compact
            missing.extend(
                [index, float(begin), float(stop)]
                for index, begin, stop in zip(range(left + 1, right), times, times[1:])
                if stop > begin
            )
        if missing:
            estimates[str(row)] = missing
    return estimates
