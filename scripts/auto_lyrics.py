"""Local bilingual lyric inference and reproducible, timing-blind catalog replay."""

import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from .album_manager_data import load_json, write_json
from .align_ctc import HebrewCTC, frame_cache_key, frame_cache_path, views
from .import_album import RATE
from .lyric_sync import _model_location
from .vocal_alignment import HZ, PHONES, synchronize


class AutomaticLyrics:
    """Reuse local checkpoints across songs. No inference request leaves this machine."""

    def __init__(self, device=None, cache=Path(".cache")):
        import torch
        self.torch = torch
        self.device = device or os.getenv("INVARBEAT_ALIGN_DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu")
        self.cache = cache
        self.singing = self.speech = None
        self.music_dir = _model_location("INVARBEAT_SYLLA_PATH", "radiant-lyrics/sylla-600m-v1", "model.safetensors")
        self.hebrew_dir = _model_location("INVARBEAT_HEBREW_CTC_PATH",
                                          "imvladikon/wav2vec2-xls-r-300m-hebrew", "model.safetensors")
        if not self.music_dir:
            raise ValueError("Set INVARBEAT_SYLLA_PATH to a local Sylla snapshot. / יש להגדיר נתיב מקומי למודל Sylla.")
        self.vocab = load_json(self.music_dir / "vocab.json")

    def _music(self, samples):
        from transformers import SeamlessM4TFeatureExtractor, Wav2Vec2BertForCTC
        if self.singing is None:
            self.singing = Wav2Vec2BertForCTC.from_pretrained(
                self.music_dir, local_files_only=True).eval().to(self.device)
            self.processor = SeamlessM4TFeatureExtractor.from_pretrained(self.music_dir, local_files_only=True)
        block, pad, step = 24 * RATE, 2 * RATE, RATE // HZ
        chunks = []
        with self.torch.inference_mode():
            for start in range(0, len(samples), block):
                lo = max(0, start - pad)
                x = samples[lo:start + block + pad]
                inputs = self.processor(x, sampling_rate=RATE, return_tensors="pt").to(self.device)
                logits = self.singing(**inputs).logits[0].float().log_softmax(-1)
                left = (start - lo) // step
                chunks.append(logits[left:left + block // step].cpu().numpy())
        return np.concatenate(chunks)

    def _hebrew(self, samples):
        if self.speech is None:
            self.speech = HebrewCTC(self.hebrew_dir, self.device)
            if self.speech.hop != 1 / HZ:
                raise ValueError("Expected 50 Hz Hebrew model / נדרש מודל עברי בקצב 50 הרץ")
        return self.speech.emissions(samples)

    def _frames(self, samples, music):
        directory = self.music_dir if music else self.hebrew_dir
        key = frame_cache_key(directory, self.device, self.torch.__version__)
        if music:
            # Reuse the acoustic pilot only for its immutable snapshot.
            revision = directory.name if directory.name == "0a228acf0c1351ad0e2734604ee921d497d861e8" else key
            key = f"sylla-v1|{revision}|24|2|{self.device}|{self.torch.__version__}"
        folder = self.cache / ("sylla-ctc-frames" if music else "lyrics-ctc-frames")
        path = frame_cache_path(key, samples, folder)
        if path.is_file():
            try:
                frames = np.load(path, allow_pickle=False)
                if frames.ndim == 2 and abs(len(frames) - len(samples) * HZ / RATE) < 3:
                    return frames
            except (OSError, ValueError, EOFError):
                pass
        frames = self._music(samples) if music else self._hebrew(samples)
        folder.mkdir(exist_ok=True, parents=True)
        with NamedTemporaryFile(dir=folder, suffix=".npy", delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            np.save(temp, frames, allow_pickle=False)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        return frames

    def align(self, original, backing, offset, duration, lines):
        """Return a timing patch for verbatim text and a verified recording pair."""
        if not lines or offset is None or not backing:
            raise ValueError("Supply lyrics and a verified pair. / נדרשים מילים וזוג הקלטות מאומת.")
        needs_hebrew = any(c in PHONES for line in lines for c in line)
        if needs_hebrew and not self.hebrew_dir:
            raise ValueError("Set INVARBEAT_HEBREW_CTC_PATH. / יש להגדיר נתיב מקומי למודל העברי.")
        audio = dict(views(original, backing, offset))
        singing = [self._frames(x, True) for x in audio.values()]
        hebrew, alphabet = [], {}
        if needs_hebrew:
            alphabet = load_json(self.hebrew_dir / "vocab.json")
            hebrew = [self._frames(x, False) for x in audio.values()]
        result = synchronize(lines, singing, self.vocab, hebrew, alphabet, audio["residual"], offset, duration)
        if not result["words"] and not result["estimatedWords"]:
            raise ValueError("No vocal match found. / לא נמצאה התאמה לשירה.")
        return result


def main():
    """Generate private candidates, ignoring all existing timestamps and benchmark labels."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--device")
    parser.add_argument("--out", type=Path, default=Path(".cache/auto-lyrics"))
    args = parser.parse_args()
    engine = AutomaticLyrics(args.device)
    songs = {s["id"]: s for s in load_json(Path("public/catalog.json")) if s.get("ref")}
    for sid in args.ids:
        if sid not in songs:
            parser.error(f"Unknown or listen-only song: {sid}")
        song = songs[sid]
        ref = load_json(Path("public" + song["ref"]))
        result = engine.align(*(Path("public" + song[k]["url"]) for k in ("original", "back")),
                              song["offset"], song["back"]["duration"], [row[2] for row in ref["lines"]])
        write_json(args.out / f"{sid}.json", result)
        print(sid, len(result["words"].keys() | result["estimatedWords"].keys()), "/", len(result["lines"]), flush=True)


if __name__ == "__main__":
    main()
