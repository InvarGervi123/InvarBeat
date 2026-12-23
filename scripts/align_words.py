"""Align supplied lyrics offline using the existing multilingual Whisper model.

Whisper's alignment head provides token times, not validated phoneme times.
Publish word boundaries only when both audio views agree.
"""
import argparse
import json
import os
from pathlib import Path
import re

import numpy as np

from .import_album import RATE, add_word_estimates, decode, isolate, vocal_envelope
from .align_lines import indexed_words


def acoustic_onset(samples, anchor):
    """Find an isolated vocal attack near the existing cue on the residual."""
    if anchor < .2:
        return None
    origin = max(0, anchor - .76)
    end = min(len(samples) / RATE, anchor + 1.05)
    window = samples[round(origin * RATE):round(end * RATE)]
    size = RATE // 100
    frames = window[:len(window) // size * size].reshape(-1, size)
    if len(frames) < 26:
        return None
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    gate = max(.001, np.quantile(rms, .25) * 3.5, np.quantile(rms, .9) * .2)
    for i in range(12, len(rms) - 12):
        stamp = origin + i / 100
        if not anchor - .34 <= stamp <= anchor + .82:
            continue
        quiet = np.mean(rms[i-12:i] < gate * .8) >= .9
        sustained = np.mean(rms[i:i+12] > gate) >= .58
        if rms[i] >= gate and quiet and sustained:
            return round(stamp, 2)
    return None


def merge_word_gaps(accepted, proposals):
    """Insert proposals only where the accepted token order and intervals allow."""
    merged = {entry[0]: entry for entry in accepted}
    for index, start, end in proposals:
        if index in merged:
            continue
        if any(
            (other < index and entry[2] > start) or (other > index and entry[1] < end)
            for other, entry in merged.items()
        ):
            continue
        merged[index] = [index, start, end]
    return [merged[index] for index in sorted(merged)]


def keep_recovered_words(reference, cue, candidates):
    """Keep recovery inside the original phrase and outside neighboring timed words."""
    timestamps = reference.get("words", {})
    accepted = timestamps.get(str(cue), [])
    start, end, _ = reference["lines"][cue]
    before = timestamps.get(str(cue - 1), [])
    after = timestamps.get(str(cue + 1), [])
    lower = max(start, before[-1][2] if before else start)
    upper = min(end, after[0][1] if after else end)
    return merge_word_gaps(accepted, [word for word in candidates if lower <= word[1] < word[2] <= upper])


class WordAligner:
    """Compare acoustic alignment of the full mix and a backing-reduced vocal."""

    def __init__(self, device="cpu", *, model_path=None, local_files_only=False):
        """Open the configured Whisper checkpoint or an explicit local snapshot."""
        if device == "cuda":
            import torch  # Load CUDA libraries before CTranslate2 on Windows.
        from faster_whisper import WhisperModel
        self.model = WhisperModel(
            str(model_path) if model_path is not None else os.environ.get("WHISPER_PATH", "turbo"),
            device=device,
            compute_type="int8_float16" if device == "cuda" else "int8",
            local_files_only=local_files_only,
        )

    def candidate(self, samples, start, end, words, language):
        """Run constrained decoder attention on a bounded audio window."""
        from faster_whisper.tokenizer import Tokenizer
        tokenizer = Tokenizer(self.model.hf_tokenizer, True, task="transcribe", language=language)
        # Edge markers absorb leading and trailing frames in monotonic DTW.
        marker = tokenizer.encode(" …")
        parts = [tokenizer.encode(" " + word) for word in words]
        seq = marker + sum(parts, []) + marker
        pcm = samples[round(start*RATE):round(end*RATE)]
        if len(pcm) < RATE // 5 or len(seq) > 350:
            return []
        features = self.model.feature_extractor(pcm)
        out = self.model.model.align(
            self.model.encode(features), tokenizer.sot_sequence, [seq],
            features.shape[-1], median_filter_width=7,
        )[0]
        indices, frames = np.asarray(out.alignments).T
        boundaries = frames[np.r_[True, np.diff(indices) > 0]] / 50 + start
        if len(boundaries) <= len(seq):
            return []
        cursor = len(marker)
        result = []
        for part in parts:
            finish = cursor + len(part)
            result.append((boundaries[cursor], boundaries[finish],
                           float(np.mean(out.text_token_probs[cursor:finish]))))
            cursor = finish
        return result

    def recover(self, reduced, aligned, cues, index, words, language, accepted):
        """Recheck missing words with neighboring sung context in both audio views."""
        a, b, _ = cues[index]
        left = index > 0 and a - cues[index-1][1] <= .85
        right = index + 1 < len(cues) and cues[index+1][0] - b <= .85
        prefix = [word for _, word in indexed_words(cues[index-1][2])] if left else []
        suffix = [word for _, word in indexed_words(cues[index+1][2])] if right else []
        start = cues[index-1][0] if left else a
        end = cues[index+1][1] if right else b
        if end - start > 26:
            return accepted
        length = min(len(reduced), len(aligned)) / RATE
        sequence = prefix + words + suffix
        first = self.candidate(reduced, max(0, start-.4), min(length,end+.42), sequence, language)
        second = self.candidate(aligned, max(0, start-.7), min(length,end+.55), sequence, language)
        if len(first) != len(sequence) or len(second) != len(sequence):
            return accepted
        proposals = []
        for k in range(len(words)):
            x, y, p = first[len(prefix)+k]
            u, v, q = second[len(prefix)+k]
            if min(p,q) < .25 or abs(x-u) > .14 or abs(y-v) > .18:
                continue
            begin, stop = round((x+u)/2, 2), round((y+v)/2, 2)
            # Keep the legacy cue as a guard and abstain on implausibly short spans.
            if max(0, a-.08) <= begin and stop <= min(length, b+.08) and stop-begin >= .075:
                proposals.append([k, begin, stop])
        return merge_word_gaps(accepted, proposals)

    def align(self, original, backing, reference, *, fill_gaps=False):
        """Return sparse word timings indexed by original cue and whitespace token."""
        vocal, back = (decode(path.read_bytes()) for path in (original, backing))
        shift = round(reference["offset"] * RATE)
        body = max(0, shift)
        front = max(0, -shift)
        aligned = np.pad(vocal, (front, len(back)))[body:body+len(back)]
        reduced = isolate(vocal, back, shift)
        vocal_envelope(original, backing, reference["offset"], residual=reduced)
        output = {}
        for i, (a, b, line) in enumerate(reference["lines"]):
            indexed = indexed_words(line)
            slots = [index for index, _ in indexed]
            words = [word for _, word in indexed]
            if not words or b-a > 26:
                if fill_gaps and (saved := reference.get("words", {}).get(str(i))):
                    output[str(i)] = saved
                continue
            he = len(re.findall(r"[\u0590-\u05ff]", line))
            en = len(re.findall(r"[A-Za-z]", line))
            lang = "he" if he > en else "en"
            if fill_gaps:
                saved = reference.get("words", {}).get(str(i), [])
                previous = [[slots.index(entry[0]), *entry[1:]] for entry in saved if entry[0] in slots]
                row = saved
                if len(previous) < len(words):
                    candidates = self.recover(reduced, aligned, reference["lines"], i, words, lang, previous)
                    row = keep_recovered_words(reference, i, [[slots[entry[0]], *entry[1:]] for entry in candidates])
                if row:
                    output[str(i)] = row
                continue
            first = self.candidate(reduced, max(0, a-.65), min(len(reduced)/RATE, b+.65), words, lang)
            second = self.candidate(aligned, max(0, a-.95), min(len(aligned)/RATE, b+.8), words, lang)
            row = []
            for k, ((x, y, p), (u, v, q)) in enumerate(zip(first, second)):
                if min(p,q) < .18 or abs(x-u) > .18 or abs(y-v) > .28:
                    continue
                start, end = round((x+u)/2, 2), round((y+v)/2, 2)
                if start < a-.42 or end > b+.6 or end-start < .055 or (row and start < row[-1][2]):
                    continue
                row.append([k, start, end])
            # DTW's first token can stick to the clip edge. An isolated acoustic
            # attack plus an agreed second word gives an independent first-word span.
            second_word = next((word for word in row if word[0] == 1), None)
            attack = acoustic_onset(reduced, a) if second_word else None
            if attack is not None and .065 <= second_word[1] - attack <= 2.3:
                row = [[0, attack, second_word[1]], *(word for word in row if word[0] > 0)]
            if row:
                output[str(i)] = [[slots[entry[0]], *entry[1:]] for entry in row]
        return output


def main():
    """Stage requested alignments under .cache for review before publication."""
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--fill-gaps", action="store_true", help="Keep published word timings and recheck missing spans")
    parser.add_argument("--visual-only", action="store_true", help="Refresh published visual estimates without running Whisper")
    args = parser.parse_args()
    if args.visual_only and args.fill_gaps:
        parser.error("--visual-only and --fill-gaps are mutually exclusive")
    catalog = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
    aligner = None if args.visual_only else WordAligner(args.device)
    for song in catalog:
        if "all" not in args.ids and song["id"] not in args.ids:
            continue
        if not song.get("ref"):
            continue
        path = Path("public" + song["ref"])
        reference = json.loads(path.read_text(encoding="utf8"))
        original, backing = (Path("public" + song[role]["url"]) for role in ("original", "back"))
        if args.visual_only:
            add_word_estimates(reference, original, backing, song["back"]["duration"])
            path.write_text(json.dumps(reference, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
            anchored = sum(map(len, reference.get("words", {}).values()))
            estimated = sum(map(len, reference.get("estimatedWords", {}).values()))
            total = sum(len(text.split()) for _, _, text in reference["lines"])
            print(f"{song['id']}: {anchored} anchored + {estimated} estimated / {total} tokens", flush=True)
            continue
        result = aligner.align(original, backing, reference, fill_gaps=args.fill_gaps)
        Path(".cache").mkdir(exist_ok=True)
        Path(".cache", song["id"]+(".gap-words.json" if args.fill_gaps else ".words.json")).write_text(json.dumps(result), encoding="utf8")
        print(song["id"], len(result), sum(map(len,result.values())), flush=True)


if __name__ == "__main__":
    main()
