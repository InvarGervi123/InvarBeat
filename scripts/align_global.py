"""Whole-recording lyric alignment over cached CTC frame scores."""

from dataclasses import dataclass
import re

import numpy as np

from .align_lines import clean
from .import_album import RATE


_SPEAKER = re.compile(r"(?:^|\()\s*([\u05d0-\u05ea]+(?:[ \t]+[\u05d0-\u05ea]+){0,2}):")
_SOUND_PAIRS = ("אע", "טת", "חכ", "קכ")
_FINAL_PAIRS = ("כך", "מם", "נן", "פף", "צץ")


@dataclass(frozen=True)
class Turn:
    """One ordered vocal turn, with word positions in the unchanged source line."""

    line: int
    speaker: str | None
    words: tuple[tuple[int, str], ...]


def lyric_turns(lines):
    """Parse declared speaker tags and preserve the original whitespace slot indices."""
    turns = []
    speaker = None
    for i, (_, _, text) in enumerate(lines):
        slots = list(enumerate(re.finditer(r"\S+", text)))
        tags = list(_SPEAKER.finditer(text))
        segments = {0: speaker}
        for tag in tags:
            segments[tag.start()] = None
            segments[tag.end()] = tag[1]
            if tag.start() == 0 and not tag.group().startswith("("):
                speaker = tag[1]
            elif (close := text.find(")", tag.end())) != -1:
                segments[close + 1] = speaker
        points = [*sorted(segments), len(text)]
        for a, b in zip(points, points[1:]):
            if a == b or any(a == tag.start() for tag in tags):
                continue
            words = tuple((slot, token) for slot, match in slots if match.end() > a and match.start() < b
                          if (token := clean(text[max(a, match.start()):min(b, match.end())])))
            if words:
                turns.append(Turn(i, segments[a], words))
    return turns


def vocal_activity(samples, count, hop):
    """Use short-time residual energy as a vocal activity proxy."""
    width = round(RATE * hop)
    audio = samples[:count * width].reshape(count, width)
    energy = 10 * np.log10(np.mean(audio * audio, axis=1) + 1e-9)
    low, high = np.percentile(energy, [15, 85])
    return np.clip((energy - low) / max(15, high - low), 0, 1)


def phonetic_scores(frames, vocab):
    """Allow penalized Hebrew grapheme alternatives without changing the targets."""
    scores = frames.copy()
    for pairs, penalty in ((_FINAL_PAIRS, .45), (_SOUND_PAIRS, 1.25)):
        for a, b in pairs:
            if a in vocab and b in vocab:
                x, y = vocab[a], vocab[b]
                scores[:, x] = np.maximum(scores[:, x], frames[:, y] - penalty)
                scores[:, y] = np.maximum(scores[:, y], frames[:, x] - penalty)
    return scores


def decode_sequence(frames, activity, turns, vocab, blank, hop, anchors):
    """Viterbi-align the whole ordered lyric sequence with optional turn deletions.

    Generic audio advances time at turn boundaries. Within a turn, CTC states
    consume the supplied graphemes. The deletion transition advances text
    without consuming audio, so unsupported or missing phrases can abstain.
    """
    targets = [[vocab.get(c) for _, word in turn.words for c in word] for turn in turns]
    supported = [i for i, target in enumerate(targets) if target and None not in target]
    if not supported or not len(frames):
        return {}
    count = len(turns)
    lengths = np.array([len(targets[i]) for i in supported])
    starts = np.r_[0, np.cumsum(2 * lengths[:-1] - 1)]
    ends = starts + 2 * lengths - 2
    owner = np.repeat(supported, 2 * lengths - 1)
    labels = np.full(int(ends[-1]) + 1, blank)
    for i, a, b in zip(supported, starts, ends):
        labels[a:b+1:2] = targets[i]
    begin = np.zeros(len(labels), dtype=bool)
    begin[starts] = True
    # Blank and repeated-label transitions use the ordinary CTC topology.
    jump = np.zeros(len(labels), dtype=bool)
    jump[2:] = (labels[2:] != blank) & (labels[2:] != labels[:-2]) & ~begin[2:]
    letters = [vocab[c] for c in vocab if len(c) == 1 and c.isalpha()]
    # Normalize the first emission of each grapheme against a uniform speech
    # symbol prior. Otherwise comparing paths of different lengths favors blank.
    symbol_reward = np.log(len(letters))
    label_reward = np.where(labels != blank, symbol_reward, 0)
    deletion = (-np.log(3) * np.arange(count + 1)).astype(np.float32)
    bounds = deletion.copy()
    scores = np.full(len(labels), -np.inf, dtype=np.float32)
    token_trace = np.empty((len(frames), len(scores)), dtype=np.uint8)
    boundary_trace = np.empty((len(frames), count + 1), dtype=np.int32)
    first_states = dict(zip(supported, starts))
    done_states = dict(zip(supported, ends))
    acoustic = phonetic_scores(frames, vocab)
    background = np.maximum(frames[:, blank], np.max(frames[:, letters], axis=1) - 1.1)
    center = np.array([anchors.get(turns[i].line, np.nan) for i in supported])
    # A line onset only constrains the first declared turn on that line.
    center[1:] = np.where(np.diff([turns[i].line for i in supported]) == 0, np.nan, center[1:])
    positions = np.arange(count + 1)
    for t, (emit, bed, voice) in enumerate(zip(acoustic, background, activity)):
        step = np.r_[-np.inf, scores[:-1]] + label_reward
        step[begin] = -np.inf
        leap = np.full(len(scores), -np.inf, dtype=np.float32)
        leap[2:] = scores[:-2] + label_reward[2:]
        leap[~jump] = -np.inf
        best = np.maximum(scores, step)
        trace = (step > scores).astype(np.uint8)
        trace[leap > best] = 2
        best = np.maximum(best, leap)
        bias = np.nan_to_num(np.minimum(5, np.abs(t * hop - center) * 2), nan=0.)
        entries = bounds[supported] + symbol_reward - bias
        entry_better = entries > best[starts]
        trace[starts[entry_better]] = 3
        best[starts] = np.maximum(best[starts], entries)
        cost = emit[labels] - bed - np.where(labels == blank, .035, .65 * (1 - voice))
        scores = best + cost
        token_trace[t] = trace

        # Prefix maxima implement all consecutive deletion transitions in one pass.
        completed = np.zeros(count + 1, dtype=bool)
        next_turn = np.asarray(supported) + 1
        completed[next_turn] = scores[ends] > bounds[next_turn]
        boundary = bounds.copy()
        boundary[next_turn] = np.maximum(boundary[next_turn], scores[ends])
        relative = boundary - deletion
        running = np.maximum.accumulate(relative)
        source = np.maximum.accumulate(np.where(relative == running, positions, 0))
        boundary_trace[t] = source * 2 + completed[source]
        bounds = running + deletion

    # Backtrack the single chronological path, preserving which turns were skipped.
    t, boundary, state = len(frames) - 1, count, None
    intervals = {}
    while t >= 0:
        if state is None:
            source, completed = divmod(int(boundary_trace[t, boundary]), 2)
            if completed:
                state = done_states[source - 1]
            else:
                boundary = source
                t -= 1
                continue
        i = owner[state]
        if labels[state] != blank:
            key = (i, (state - first_states[i]) // 2)
            if key in intervals:
                intervals[key][0] = t
            else:
                intervals[key] = [t, t+1]
        move = token_trace[t, state]
        if move == 3:
            boundary, state = i, None
        else:
            state -= int(move)
        t -= 1

    results = {}
    for i in supported:
        if (i, 0) not in intervals:
            continue
        cursor = 0
        words = []
        for slot, word in turns[i].words:
            run = [intervals[i, block] for block in range(cursor, cursor + len(word))]
            probs = [float(np.exp(acoustic[a:b, vocab[c]]).mean()) for (a, b), c in zip(run, word)]
            words.append([slot, round(run[0][0] * hop, 3), round(run[-1][1] * hop, 3),
                          sum(probs) / len(probs)])
            cursor += len(word)
        results[i] = words
    return results
