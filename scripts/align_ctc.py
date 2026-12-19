"""Hebrew grapheme alignment and acoustic evidence for offline lyric timing."""

from collections import defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile

import numpy as np

from .align_lines import clean, indexed_words, lexical_tokens
from .import_album import RATE, decode, isolate


def ctc_path(emissions, tokens, blank):
    """Return a frame interval and mean posterior for each supplied target token."""
    return _scored_path(emissions, tokens, blank)[0]


def frame_cache_key(path, device, torch_version):
    """Identify cached posteriors from the local model files and inference backend."""
    directory = Path(path).resolve()
    files = [p for p in directory.iterdir() if p.suffix in (".safetensors", ".bin", ".json")]
    revision = [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(files)]
    return f"ctc-frames-v1|{directory}|{revision}|{device}|{torch_version}"


def frame_cache_path(key, samples, folder):
    """Locate a posterior cache entry for the exact audio and model identity."""
    digest = sha256(key.encode("utf8"))
    digest.update(np.ascontiguousarray(samples).view(np.uint8))
    return folder / (digest.hexdigest() + ".npy")


def _scored_path(emissions, tokens, blank, excluded_start=None, *, free_edges=False):
    """Score a CTC path with an optional forbidden first-token onset interval."""
    if not tokens or len(emissions) < len(tokens):
        return [], -np.inf
    labels = np.full(2 * len(tokens) + 1, blank, dtype=int)
    labels[1::2] = tokens
    skip = np.zeros(len(labels), dtype=bool)
    skip[2:] = (labels[2:] != blank) & (labels[2:] != labels[:-2])
    previous = np.full(len(labels), -np.inf, dtype=np.float32)
    previous[0] = 0
    back = np.empty((len(emissions), len(labels)), dtype=np.uint8)
    step = np.full_like(previous, -np.inf)
    jump = step.copy()
    for i, frame in enumerate(emissions):
        step[1:] = previous[:-1]
        jump[2:] = previous[:-2]
        jump[~skip] = -np.inf
        if excluded_start is not None and excluded_start[0] <= i <= excluded_start[1]:
            step[1] = -np.inf
        move = (step > previous).astype(np.uint8)
        best = np.maximum(previous, step)
        move[jump > best] = 2
        back[i] = move
        costs = frame[labels]
        if free_edges:
            costs = costs - frame.max()
            costs[0] = costs[-1] = 0
        previous = np.maximum(best, jump) + costs
    state = len(labels) - 1 - int(previous[-2] > previous[-1])
    score = float(previous[state])
    if not np.isfinite(previous[state]):
        return [], score
    frames = np.empty(len(emissions), dtype=int)
    for i in range(len(emissions) - 1, -1, -1):
        frames[i] = state
        state -= int(back[i, state])
    starts = np.flatnonzero(np.r_[True, frames[1:] != frames[:-1]])
    return ([(a, b, float(np.exp(emissions[a:b, labels[frames[a]]]).mean()))
             for a, b in zip(starts, np.r_[starts[1:], len(frames)]) if frames[a] % 2], score)


class HebrewCTC:
    """Align native Hebrew graphemes with a local wav2vec2 model."""

    def __init__(self, path, device):
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2FeatureExtractor, Wav2Vec2CTCTokenizer

        self.torch = torch
        self.device = device
        self.model = Wav2Vec2ForCTC.from_pretrained(path, local_files_only=True).eval().to(device)
        self.processor = Wav2Vec2FeatureExtractor.from_pretrained(path, local_files_only=True)
        self.tokenizer = Wav2Vec2CTCTokenizer.from_pretrained(path, local_files_only=True)
        self.vocab = self.tokenizer.get_vocab()
        self.blank = self.model.config.pad_token_id
        self.hop = self.model.config.inputs_to_logits_ratio / RATE
        self.cache_key = frame_cache_key(path, device, torch.__version__)

    def emissions(self, samples):
        """Score overlapping audio chunks and return frames on the input clock."""
        hop = round(self.hop * RATE)
        block = 1000 * hop
        context = 100 * hop
        rows = []
        with self.torch.inference_mode():
            for start in range(0, len(samples), block):
                lo = max(0, start - context)
                hi = min(len(samples), start + block + context)
                if hi - lo < 400:
                    break
                features = self.processor(samples[lo:hi], sampling_rate=RATE,
                                          return_tensors="pt").input_values.to(self.device)
                logits = self.model(features).logits[0].float().log_softmax(-1).cpu().numpy()
                left = (start - lo) // hop
                rows.append(logits[left:left + block // hop])
        return np.concatenate(rows) if rows else np.empty((0, self.model.config.vocab_size))

    def cached_emissions(self, samples, folder):
        """Reuse frame scores for identical audio and model files across local runs."""
        path = frame_cache_path(self.cache_key, samples, folder)
        if path.is_file():
            try:
                return np.load(path, allow_pickle=False)
            except (OSError, ValueError):
                pass
        frames = self.emissions(samples)
        folder.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=folder, suffix=".npy", delete=False) as temp:
            np.save(temp, frames, allow_pickle=False)
        temporary = Path(temp.name)
        try:
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return frames

    def align(self, emissions, words, start=None, end=None, *, constrained=False, free_edges=False):
        """Return word intervals and scores, plus grapheme evidence and a margin for constrained fits."""
        first_frame = (start or 0) / self.hop
        lo = max(0, int(np.ceil(first_frame - 1e-8)) if constrained else int(first_frame))
        hi = len(emissions) if end is None else min(len(emissions), int(end / self.hop))
        parts = [[self.vocab.get(letter) for letter in word] for word in words]
        if not parts or any(not part or None in part for part in parts):
            return ([], 0) if constrained else []
        tokens = [token for part in parts for token in part]
        window = emissions[lo:hi]
        spans, score = _scored_path(window, tokens, self.blank, free_edges=free_edges)
        if not spans:
            return ([], 0) if constrained else []
        if constrained:
            origin = spans[0][0]
            radius = round(.24 / self.hop)
            _, alternative = _scored_path(window, tokens, self.blank, (origin - radius, origin + radius),
                                          free_edges=free_edges)
        output, cursor = [], 0
        for part in parts:
            row = spans[cursor:cursor + len(part)]
            word = [round((lo + row[0][0]) * self.hop, 3), round((lo + row[-1][1]) * self.hop, 3),
                    float(np.mean([x[2] for x in row]))]
            if constrained:
                word.append([((lo + a) * self.hop, (lo + b) * self.hop, p) for a, b, p in row])
            output.append(word)
            cursor += len(part)
        return (output, score - alternative) if constrained else output


def recognition(model, audio, language):
    """Return normalized recognized words and original-clock times."""
    segments, _ = model.transcribe(audio, language=language, word_timestamps=True,
                                  condition_on_previous_text=False, beam_size=3, temperature=0)
    return [(clean(w.word), float(w.start), float(w.end))
            for segment in segments for w in (segment.words or []) if clean(w.word)]


def anchors(lines, heard):
    """Collect exact lyric matches and retain each matched input word index."""
    supplied = [(i, j, clean(w)) for i, line in enumerate(lines)
                for j, w in enumerate(lexical_tokens(line[2]))]
    found = defaultdict(list)
    match = SequenceMatcher(None, [w for _, _, w in supplied], [w for w, _, _ in heard], autojunk=False)
    for a, b, n in match.get_matching_blocks():
        for (i, j, _), (_, start, end) in zip(supplied[a:a+n], heard[b:b+n]):
            found[i].append([j, start, end])
    return found


def acoustic_candidates(model, frames, lines, found, *, include_global=True):
    """Compare unconstrained song-length CTC and local ASR-window CTC."""
    words = [[clean(w) for w in lexical_tokens(line[2])] for line in lines]
    by_line = {}
    supported = {i: row for i, row in enumerate(words)
                 if row and all(c in model.vocab for word in row for c in word)}
    full = model.align(frames, [word for row in supported.values() for word in row]) if include_global else []
    cursor = 0
    for i, row in supported.items():
        if full:
            by_line[i] = full[cursor:cursor+len(row)]
        cursor += len(row)
    local = {}
    for i, hits in found.items():
        if i not in supported or len(hits) < max(2, len(words[i]) / 2) or hits[-1][2] - hits[0][1] > 25:
            continue
        row = model.align(frames, words[i], hits[0][1] - 1, hits[-1][2] + 1)
        if row:
            local[i] = row
    return by_line, local


def views(original, backing, offset):
    """Return audio views on the full original clock, retaining uncovered edges."""
    samples = decode(original.read_bytes())
    yield "mix", samples
    if backing is not None and offset is not None:
        shift = round(offset * RATE)
        reduced = isolate(samples, decode(backing.read_bytes()), shift)
        aligned = samples.copy()
        a, b = max(0, shift), max(0, -shift)
        count = min(len(samples) - a, len(reduced) - b)
        if count > 0:
            aligned[a:a+count] = reduced[b:b+count]
            yield "residual", aligned


def corroborate(left, right, recognition_hits):
    """Keep only dual-view CTC spans corroborated by recognition of the supplied words."""
    if len(left) != len(right) or not left:
        return None
    a, b = left[0][0], left[-1][1]
    if (b - a > 25 or abs(a - right[0][0]) > .18 or abs(b - right[-1][1]) > .28
            or min(mean(w[2] for w in left), mean(w[2] for w in right)) < .15):
        return None
    supporting = set()
    for hits in recognition_hits:
        for i, start, end in hits:
            x, y, _ = left[i]
            if abs(start - x) <= .85 and abs(end - y) <= .85:
                supporting.add(i)
    if len(supporting) < max(2, len(left) / 3):
        return None
    words = []
    for i, ((start, end, first), (other_start, other_end, second)) in enumerate(zip(left, right)):
        if (min(first, second) >= .12 and max(first, second) >= .26
                and abs(start - other_start) <= .18 and abs(end - other_end) <= .28
                and min(end - start, other_end - other_start) >= .039):
            words.append([i, round((start + other_start) / 2, 3),
                          round((end + other_end) / 2, 3)])
    return {"span": [round((a + right[0][0]) / 2, 3), round((b + right[-1][1]) / 2, 3)],
            "words": words, "support": len(supporting)}


def consensus(candidates, hits, count, alternate="residual"):
    """Compare original-clock predictions and abstain on conflicting placements."""
    output = {}
    for i in range(count):
        line_hits = [view.get(i, []) for view in hits]
        proposals = []
        for a, b in product(candidates.get("mix", []), candidates.get(alternate, [])):
            if proposal := corroborate(a.get(i, []), b.get(i, []), line_hits):
                proposals.append(proposal)
        if not proposals:
            continue
        if (max(p["span"][0] for p in proposals) - min(p["span"][0] for p in proposals) > .35
                or max(p["span"][1] for p in proposals) - min(p["span"][1] for p in proposals) > .5):
            continue
        output[i] = max(proposals, key=lambda p: (p["support"], len(p["words"])))
    return output


class HebrewLyricAligner:
    """Run both local recognizers and CTC, returning review data without editing drafts."""

    def __init__(self, ctc_path, hebrew_path, general, device):
        from faster_whisper import WhisperModel

        if not (Path(hebrew_path) / "model.bin").is_file():
            raise ValueError("Set INVARBEAT_HEBREW_WHISPER_PATH to the local ivrit.ai CTranslate2 model directory.")
        self.ctc = HebrewCTC(ctc_path, device)
        self.general = general
        self.hebrew = WhisperModel(str(Path(hebrew_path).resolve()), device=device, local_files_only=True,
                                   compute_type="int8_float16" if device == "cuda" else "int8")

    def propose(self, original, backing, offset, cues, *, isolated=None, retained_words=None):
        """Return line and sparse word proposals, keeping saved cue bounds intact.

        The optional isolated array must cover the original recording at 16 kHz.
        Without a verified pair offset, proposals stay on the original clock.
        """
        audio = dict(views(original, backing, offset))
        if isolated is not None:
            if isolated.shape != audio["mix"].shape:
                raise ValueError("The isolated vocals must have the original length at 16 kHz.")
            audio["demucs"] = isolated
        alternate = "residual" if "residual" in audio else "demucs"
        candidates, matches, scores = defaultdict(list), [], []
        if alternate in audio:
            for view in ("mix", alternate):
                samples = audio[view]
                frames = self.ctc.cached_emissions(samples, Path(".cache/lyrics-ctc-frames"))
                scores.append(frames)
                if all(start is not None and end is not None for start, end, _ in cues):
                    continue
                for i, model in enumerate((self.general, self.hebrew)):
                    hits = anchors(cues, recognition(model, samples, "he"))
                    full, local = acoustic_candidates(self.ctc, frames, cues, hits, include_global=i == 0)
                    if i == 0:
                        candidates[view].append(full)
                    candidates[view].append(local)
                    matches.append(hits)
        proposals = consensus(candidates, matches, len(cues), alternate)
        duration = len(audio["mix"]) / RATE
        back_duration = len(decode(backing.read_bytes())) / RATE if backing and offset is not None else None
        seed = review_proposals(cues, proposals, duration, offset, back_duration)
        if len(scores) == 2 and offset is not None and back_duration is not None:
            from .lyric_gap_recovery import recover_gaps

            return recover_gaps(self.ctc, scores, seed, offset, back_duration, retained_words=retained_words)
        return seed


def review_proposals(cues, proposals, duration, offset, back_duration):
    """Map supported intervals to the backing clock and reject conflicts with draft cues."""
    proposals = {i: proposal for i, proposal in proposals.items()
                 if cues[i][0] is None and cues[i][1] is None}
    output, report, words = [], [], {}
    previous = 0
    for i, (start, end, text) in enumerate(cues):
        entry = {"line": i, "originalProposal": None, "originalWords": []}
        entry["reason"] = "insufficient agreement between audio views and recognition"
        if start is not None and end is not None:
            entry["reason"] = "existing timing retained"
            previous = end
        elif start is not None or end is not None:
            entry["reason"] = "existing partial timing retained"
        elif (proposal := proposals.get(i)) is not None:
            a, b = proposal["span"]
            conflict = any(j < i and row["span"][1] > a or j > i and row["span"][0] < b
                           for j, row in proposals.items())
            if conflict or not 0 <= a < b <= duration:
                entry["reason"] = "overlapping, out-of-order or out-of-range proposal"
            else:
                slots = [slot for slot, _ in indexed_words(text)]
                entry["originalProposal"] = [a, b]
                entry["originalWords"] = [[slots[j], x, y] for j, x, y in proposal["words"]]
                entry["reason"] = "original-clock proposal only; pair offset is unverified"
                if offset is not None and back_duration is not None:
                    x, y = round(a - offset, 3), round(b - offset, 3)
                    limit = next((row[0] for row in cues[i+1:] if row[0] is not None), back_duration)
                    if previous <= x < y <= min(limit, back_duration):
                        start, end, previous = x, y, y
                        if entry["originalWords"]:
                            words[str(i)] = [[j, round(u - offset, 3), round(v - offset, 3)]
                                             for j, u, v in entry["originalWords"]]
                        entry["reason"] = "automated proposal; review required"
                    else:
                        entry["reason"] = "proposal conflicts with draft or backing duration"
        output.append([start, end, text])
        report.append(entry)
    timed = sum(a is not None and b is not None for a, b, _ in output)
    return {"lines": output, "words": words, "matched": timed, "unmatched": len(cues) - timed,
            "review": report, "reviewOnly": True}
