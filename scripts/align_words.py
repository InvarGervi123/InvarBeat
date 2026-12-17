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

from .import_album import RATE, decode, isolate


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


class WordAligner:
    """Compare acoustic alignment of the full mix and a backing-reduced vocal."""

    def __init__(self, device="cpu"):
        if device == "cuda":
            import torch  # Load CUDA libraries before CTranslate2 on Windows.
        from faster_whisper import WhisperModel
        self.model = WhisperModel(
            os.environ.get("WHISPER_PATH", "turbo"),
            device=device,
            compute_type="int8_float16" if device == "cuda" else "int8",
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

    def align(self, original, backing, reference):
        """Return sparse word timings indexed by original cue and whitespace token."""
        vocal, back = (decode(path.read_bytes()) for path in (original, backing))
        shift = round(reference["offset"] * RATE)
        body = max(0, shift)
        front = max(0, -shift)
        aligned = np.pad(vocal, (front, len(back)))[body:body+len(back)]
        reduced = isolate(vocal, back, shift)
        output = {}
        for i, (a, b, line) in enumerate(reference["lines"]):
            words = re.findall(r"\S+", line)
            if not words or b-a > 26:
                continue
            he = len(re.findall(r"[\u0590-\u05ff]", line))
            en = len(re.findall(r"[A-Za-z]", line))
            lang = "he" if he > en else "en"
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
                output[str(i)] = row
        return output


def main():
    """Stage requested alignments under .cache for review before publication."""
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    catalog = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
    aligner = WordAligner(args.device)
    for song in catalog:
        if "all" not in args.ids and song["id"] not in args.ids:
            continue
        if not song.get("ref"):
            continue
        reference = json.loads(Path("public"+song["ref"]).read_text(encoding="utf8"))
        result = aligner.align(Path("public"+song["original"]["url"]), Path("public"+song["back"]["url"]), reference)
        Path(".cache").mkdir(exist_ok=True)
        Path(".cache", song["id"]+".words.json").write_text(json.dumps(result), encoding="utf8")
        print(song["id"], len(result), sum(map(len,result.values())), flush=True)


if __name__ == "__main__":
    main()
