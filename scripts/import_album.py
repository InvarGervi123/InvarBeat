"""Build static song assets from an immutable ZIP. No Python runs on the site."""

import os
import subprocess
import tempfile
import argparse, hashlib, io, json, re, zipfile
from pathlib import Path
import numpy as np
from scipy import signal
import soundfile as sf
import parselmouth

if __package__:
    from .lyric_estimates import FRAME_SECONDS, estimate_words
else:
    from lyric_estimates import FRAME_SECONDS, estimate_words

RATE = 16000
CACHE = Path(".cache")
OUT = Path("public/songs")


def decode(data):
    """Downmix before polyphase resampling to a common analysis clock."""
    x, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    return signal.resample_poly(x.mean(axis=1), RATE, sr)


def alignment(v, b):
    """Estimate master minus backing lag in samples. Cross-correlate independent windows by FFT and normalize each peak by the two local energies. Absolute correlation tolerates polarity inversion."""
    # Search the full master for three independent backing excerpts
    results = []
    for frac in [0.18, 0.5, 0.82]:
        size = min(6 * RATE, len(b) // 4)
        start = int(frac * len(b)) - size // 2
        clip = b[start : start + size]
        corr = signal.correlate(v, clip, mode="valid", method="fft")
        i = np.argmax(abs(corr))
        strength = abs(corr[i]) / (
            np.linalg.norm(v[i : i + size]) * np.linalg.norm(clip) + 1e-8
        )
        results.append((int(i - start), round(float(strength), 3)))
    return results


def tracks(z):
    """Stream usable members, ignoring paths, metadata and repeated audio bytes. Only digest-derived paths are written to disk."""
    seen = set()
    for f in z.infolist():
        if not f.filename.lower().endswith((".mp3", ".wav", ".flac", ".ogg")):
            continue
        data = z.read(f)
        key = hashlib.sha256(data).hexdigest()[:16]
        name = Path(f.filename).name
        if key in seen:
            print("duplicate", name)
            continue
        seen.add(key)
        yield name, key, data


def normalize(name):
    """Collapse case and punctuation for pairing only. TOXIC is the instrumental for INVAR. SUNNY corresponds to the Hebrew title."""
    key = re.sub(
        r"[\W_]+", "", name.casefold().replace("קריוקי", "").replace("instrumental", "")
    )
    return {"sunny": "סאני", "toxic": "invar"}.get(key, key)


def verified(checks):
    """Require shared waveform in all three windows and less than 25 ms lag drift. Different-length intros are fine. A time-stretched mix needs manual review."""
    return (
        min(c for _, c in checks) > 0.15
        and np.ptp([s for s, _ in checks]) < RATE * 0.025
    )


def isolate(v, b, offset):
    """Align the master on the backing clock. Suppress energy shared with the instrumental in overlapping Fourier bins, preserving the original phase. This reduces bleed but cannot untangle all harmonies."""
    x = np.pad(v, (max(0, -offset), len(b)))[max(offset, 0) :][: len(b)]

    # Estimate relative gain on backing-dominated bins, suppress shared energy.
    def spectrum(y):
        return signal.stft(y, nperseg=1024, noverlap=768)[2]

    mix = spectrum(x)
    backing = abs(spectrum(b))
    mag = abs(mix)
    gain = (
        np.median(mag[backing > 0.004] / backing[backing > 0.004])
        if backing.max() > 0.004
        else 1
    )
    mask = np.clip(1 - 1.16 * gain * backing / (mag + 1e-7), 0, 1)
    return signal.istft(mix * mask, nperseg=1024, noverlap=768)[1][: len(b)]


def pitches(x):
    """Use Praat autocorrelation on 40 ms centers. Twelve logarithmic semitones double frequency and MIDI 69 corresponds to 440 Hz. Reserve zero for unreliable or quiet windows."""
    p = parselmouth.Sound(x, RATE).to_pitch_ac(
        time_step=0.04,
        pitch_floor=78,
        pitch_ceiling=900,
        silence_threshold=0.075,
        voicing_threshold=0.56,
    )
    notes = np.zeros(int(np.ceil(len(x) / 640)), int)
    for t, f in zip(p.xs(), p.selected_array["frequency"]):
        if f:
            notes[int(t / 0.04)] = round(69 + 12 * np.log2(f / 440))
    return notes.tolist()


model = None


def lyrics(x, device):
    """Load local Whisper once per batch. Group word timings into short lines. These are drafts and may be overridden without running inference again."""
    global model
    if model is None:
        if device == "cuda":
            import torch
        from faster_whisper import WhisperModel

        model = WhisperModel(
            os.environ.get("WHISPER_PATH", "turbo"),
            device=device,
            compute_type="int8_float16" if device == "cuda" else "int8",
        )
    segments, info = model.transcribe(
        x,
        word_timestamps=True,
        condition_on_previous_text=False,
        beam_size=3,
        temperature=0,
    )
    lines = []
    for seg in segments:
        text = ""
        for w in seg.words:
            if not text:
                start = w.start
            text += w.word
            if len(text) >= 32 or w.end - start > 4 or w == seg.words[-1]:
                if text.strip() and start < len(x) / RATE:
                    lines.append([start, min(w.end, len(x) / RATE), text.strip()])
                text = ""
    return lines


order = [
    "mynameisyoav",
    "סאני",
    "איירוןביצה",
    "נוסעברכבי",
    "בואיתמי",
    "ביזנסשפיכי",
    "יםהשמן",
    "ישנםבנים",
    "לשנואאתהגבר",
    "invar",
    "שירהאלפבית",
]


def analyze(v, b, device, *, transcribe=True):
    """Gate scoring on verified alignment and at least one second of voiced frames. Never expose raw voice estimates from an unverified match."""
    master, back = decode(v), decode(b)
    checks = alignment(master, back)
    print("alignment", checks, flush=True)
    if not verified(checks):
        return {}
    shift = int(np.median([s for s, _ in checks]))
    voice = isolate(master, back, shift)
    pitch = pitches(voice)
    if sum(bool(n) for n in pitch) < 25:
        return {}
    return dict(
        offset=shift / RATE, pitch=pitch, lines=lyrics(voice, device) if transcribe else [], checks=checks
    )


def review_pitch(vocal_file, backing_file, reference):
    """Exclude frames where browser and offline estimators disagree on the melody."""
    master, backing = (decode(p.read_bytes()) for p in (vocal_file, backing_file))
    voice = isolate(master, backing, round(reference["offset"] * RATE))
    with tempfile.TemporaryDirectory() as folder:
        notes = Path(folder) / "notes.json"
        notes.write_text(json.dumps(reference["pitch"]), encoding="utf8")
        output = subprocess.check_output(
            ["node", "scripts/review_pitch.mjs", str(notes)],
            input=voice.astype("<f4").tobytes(),
        )
    return json.loads(output)


def _save_cache(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(json.dumps(value).encode())
    Path(stream.name).replace(path)


def cached_reference(vocal, backing, device="cpu", *, transcribe=True):
    """Reuse analysis by audio hashes. Hand-timed lyrics never invoke Whisper."""
    CACHE.mkdir(exist_ok=True)
    key = "-".join(path.stem for path in (vocal, backing))
    analysis = CACHE / (key + ".v1.json")
    pitch_only = CACHE / (key + ".melody-v1.json")
    if analysis.exists() or transcribe:
        cache = analysis
    else:
        cache = pitch_only
    if not cache.exists():
        data = analyze(vocal.read_bytes(), backing.read_bytes(), device, transcribe=transcribe)
        _save_cache(cache, data)
    reference = json.loads(cache.read_text(encoding="utf8"))
    if not reference:
        return {}
    reviewed = analysis.with_suffix(".pitch-v4.json")
    if not reviewed.exists():
        _save_cache(reviewed, review_pitch(vocal, backing, reference))
    reference["pitch"] = json.loads(reviewed.read_text(encoding="utf8"))
    if not transcribe:
        reference["lines"] = []
    return reference if sum(bool(note) for note in reference["pitch"]) >= 25 else {}


def vocal_envelope(vocal, backing, offset, *, residual=None):
    """Cache backing-reduced RMS at 10 ms resolution by input bytes and lag."""
    master, instrumental = vocal.read_bytes(), backing.read_bytes()
    shift = round(offset * RATE)
    key = "-".join(hashlib.sha256(data).hexdigest()[:24] for data in (master, instrumental))
    CACHE.mkdir(exist_ok=True)
    path = CACHE / f"{key}.{shift}.lyric-rms-v1.npy"
    if path.exists():
        return np.load(path, allow_pickle=False)
    voice = residual
    if voice is None:
        voice = isolate(decode(master), decode(instrumental), shift)
    hop = round(FRAME_SECONDS * RATE)
    frames = np.pad(voice, (0, -len(voice) % hop)).reshape(-1, hop)
    envelope = np.sqrt(np.mean(frames ** 2, axis=1))
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as temporary:
        np.save(temporary, envelope, allow_pickle=False)
    Path(temporary.name).replace(path)
    return envelope


def add_word_estimates(reference, vocal, backing, seconds, *, residual=None):
    """Derive display-only timing from current cues and anchors, replacing stale estimates."""
    lines, words = reference["lines"], reference.get("words", {})
    closed = set(reference.get("vocalOnly", []))
    estimates = {k: row for k, row in reference.pop("estimatedWords", {}).items() if int(k) in closed}
    if any(row not in closed and a is not None and b is not None and a < b and
           len(text.split()) > len(words.get(str(row), words.get(row, [])))
           for row, (a, b, text) in enumerate(lines)):
        envelope = vocal_envelope(vocal, backing, reference["offset"], residual=residual)
        legacy = [cue if i not in closed else [None, None, cue[2]] for i, cue in enumerate(lines)]
        estimates.update(estimate_words(legacy, words, seconds, envelope if envelope.size else None))
    if estimates:
        reference["estimatedWords"] = estimates
    return reference


def duration(data):
    """Count decoded samples because variable bitrate headers can misreport time."""
    audio, rate = sf.read(io.BytesIO(data), dtype='float32')
    return round(len(audio) / rate, 3)


def run():
    """Export the library, including unpaired tracks. Cache by both file digests. Apply hand corrections last so edits survive reimports."""
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("--album-id", help="Assign imported songs to an existing album")
    parser.add_argument("--first", action="store_true")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    catalog_path = Path("public/catalog.json")
    existing = json.loads(catalog_path.read_text(encoding="utf8")) if catalog_path.exists() else []
    if args.album_id:
        albums = json.loads(Path("public/albums.json").read_text(encoding="utf8"))
        if args.album_id not in {album["id"] for album in albums}:
            parser.error("unknown --album-id")
    groups = {}
    with zipfile.ZipFile(args.archive) as z:
        for name, key, data in tracks(z):
            stem = Path(name).stem
            instrumental = bool(re.search("קריוקי|instrumental", stem, re.I))
            artist, _, title = stem.rpartition(" - ")
            norm = normalize(title)
            role = "back" if instrumental else "original"
            if role in groups.setdefault(norm, {}):
                print("ambiguous", name)
                norm += key
            dest = OUT / (key + Path(name).suffix.lower())
            if dest.exists() and dest.read_bytes() != data:
                raise ValueError(f"Existing audio differs from source: {dest}")
            if not dest.exists():
                dest.write_bytes(data)
            groups.setdefault(norm, {})[role] = dict(
                name=name,
                url="/" + dest.relative_to("public").as_posix(),
                duration=duration(data),
            )
    songs = []
    for norm, g in sorted(
        groups.items(),
        key=lambda pair: order.index(pair[0]) if pair[0] in order else 99,
    ):
        base = g.get("original") or g["back"]
        artist, _, title = Path(base["name"]).stem.rpartition(" - ")
        sid = hashlib.sha256(norm.encode()).hexdigest()[:12]
        song = dict(
            id=sid,
            title=title,
            artist=artist,
            art=order.index(norm) if norm in order else 9,
            **g,
        )
        previous = next((entry for entry in existing if entry["id"] == sid), {})
        album_id = args.album_id or previous.get("albumId")
        if album_id:
            song["albumId"] = album_id
        print(title, flush=True)
        if len(g) == 2:
            paths = [Path("public" + g[k]["url"]) for k in ("original", "back")]
            ref = cached_reference(*paths, args.device)
            if ref:
                edit = Path("corrections") / (sid + ".json")
                if edit.exists():
                    ref.update(json.loads(edit.read_text(encoding="utf-8-sig")))
                ref["lines"] = [
                    [round(a, 3), round(b, 3), text] for a, b, text in ref["lines"]
                ]
                add_word_estimates(ref, *paths, g["back"]["duration"])
                song["offset"] = ref["offset"]
                song["ref"] = "/songs/" + sid + ".json"
                Path("public" + song["ref"]).write_text(
                    json.dumps(ref, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf8",
                )
                print(
                    sum(bool(n) for n in ref["pitch"]),
                    "frames",
                    len(ref["lines"]),
                    "lines",
                )
        if "ref" not in song:
            print("listen only", title)
        songs.append(song)
        if args.first:
            break
    if not args.first:
        # A ZIP refresh updates matching IDs without removing managed singles or albums.
        imported = {song["id"]: song for song in songs}
        songs = [imported.pop(song["id"], song) for song in existing] + list(imported.values())
    Path(".cache/sample.json" if args.first else "public/catalog.json").write_text(
        json.dumps(songs, ensure_ascii=False, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    run()
