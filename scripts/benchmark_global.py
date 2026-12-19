"""Compare whole-sequence CTC and saved results on two private recordings."""

import argparse
from collections import defaultdict
from importlib.metadata import version
from math import prod
from pathlib import Path
from statistics import mean

import numpy as np

from .album_manager_data import CatalogDraft, load_json, lyric_rows, write_json
from .align_ctc import frame_cache_key, frame_cache_path, views
from .align_global import decode_sequence, lyric_turns, vocal_activity
from .import_album import RATE


CONTROL = "f7977cf48f93"
SPOKEN = "250beede40a94493"


def compare_paths(paths, turns, offset, duration):
    """Report path estimates separately from estimates corroborated across audio views."""
    fused, mix, residual = paths
    by_line = defaultdict(list)
    for i, turn in enumerate(turns):
        by_line[turn.line].append(i)
    estimates, corroborated = {}, {}
    words, partial_words = {}, {}
    for line, indexes in by_line.items():
        if not all(i in fused for i in indexes):
            continue
        rows = [w for i in indexes for w in fused[i]]
        start, end = round(rows[0][1] - offset, 3), round(rows[-1][2] - offset, 3)
        if not 0 <= start < end <= duration:
            continue
        estimates[str(line)] = [start, end]
        if not all(i in mix and i in residual for i in indexes):
            continue
        other_paths = [[w for i in indexes for w in path[i]] for path in (mix, residual)]
        if any(abs(rows[0][1] - other[0][1]) > .24 or abs(rows[-1][2] - other[-1][2]) > .32
               for other in other_paths):
            continue
        agreed = [[slot, round(a - offset, 3), round(b - offset, 3)]
                  for (slot, a, b, p), x, y in zip(rows, *other_paths)
                  if p >= .20 and min(x[3], y[3]) >= .12 and b - a >= .039
                  and max(abs(a - x[1]), abs(a - y[1])) <= .18
                  and max(abs(b - x[2]), abs(b - y[2])) <= .28]
        if agreed:
            partial_words[str(line)] = agreed
        if agreed and agreed[0][0] == rows[0][0] and agreed[-1][0] == rows[-1][0]:
            corroborated[str(line)] = [start, end]
            words[str(line)] = partial_words.pop(str(line))
    return estimates, corroborated, words, partial_words


def metrics(onsets, references):
    """Score only available independently marked onsets and report abstentions."""
    errors = {i: round((onsets[i] - expected) * 1000) for i, expected in references.items() if i in onsets}
    return {"lines": len(onsets), "labeled": len(references), "measured": len(errors),
            "maeMs": round(mean(map(abs, errors.values()))) if errors else None, "errorsMs": errors}


def main():
    """Run a cache-only benchmark and write private estimates without editing any draft."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--cached-device", default="cuda")
    args = parser.parse_args()
    key = frame_cache_key(args.model, args.cached_device, version("torch"))
    config = load_json(args.model / "config.json")
    vocab = load_json(args.model / "vocab.json")
    blank, hop = config["pad_token_id"], prod(config["conv_stride"]) / RATE
    cache = Path(".cache/lyrics-ctc-frames")
    draft = CatalogDraft()
    report = {}
    for song_id in (CONTROL, SPOKEN):
        song = next(s for s in draft.songs if s["id"] == song_id)
        if song_id == CONTROL:
            lines = load_json(draft.path(song["ref"]))["lines"]
            pilot = load_json(Path(".cache/lyrics-pilot.json"))
            baseline = pilot[song_id]["methods"]["ctc:consensus:residual"]
            current = {i: t - song["offset"] for i, t in baseline["onsets"].items()}
            current_words = baseline["wordProposals"]
            anchors = {}  # Keep every evaluation marker and its line timing blind.
        else:
            lines = lyric_rows(Path("corrections/invarbeat-new-lyrics.json"), song["title"])
            baseline = load_json(draft.folder / "reviews" / f"{song_id}.ctc-gaps.json")
            if [r[2] for r in lines] != [r[2] for r in baseline["lines"]]:
                raise ValueError("Saved review text differs from supplied lyrics")
            current = {str(i): r[0] for i, r in enumerate(baseline["lines"]) if r[0] is not None}
            current_words = sum(map(len, baseline["words"].values()))
            anchors = {int(i): start + song["offset"] for i, start in current.items()
                       if len(baseline["words"].get(i, [])) >= 2}
        references = load_json(Path("tests/lyrics-onsets.json")).get(song_id, {})
        offset, duration = song["offset"], song["back"]["duration"]
        original, backing = (draft.path(song[role]["url"]) for role in ("original", "back"))
        audio_views = dict(views(original, backing, offset))
        paths = [frame_cache_path(key, audio_views[view], cache) for view in ("mix", "residual")]
        mix, residual = (np.load(path, allow_pickle=False) for path in paths)
        size = min(len(mix), len(residual), len(audio_views["residual"]) // round(RATE * hop))
        mix, residual = mix[:size], residual[:size]
        activity = vocal_activity(audio_views["residual"], size, hop)
        turns = lyric_turns(lines)
        paths = [decode_sequence(frames, activity, turns, vocab, blank, hop, anchors)
                 for frames in ((mix + residual) * .5, mix, residual)]
        estimates, proposals, words, partial = compare_paths(paths, turns, offset, duration)
        new = metrics({i: span[0] for i, span in proposals.items()}, references)
        raw = metrics({i: span[0] for i, span in estimates.items()}, references)
        old = metrics(current, references)
        shared = old["errorsMs"].keys() & new["errorsMs"].keys()
        raw_shared = old["errorsMs"].keys() & raw["errorsMs"].keys()
        entry = report[song_id] = {
            "title": song["title"], "lineCount": len(lines), "speakerTurns": len(turns),
            "current": old | {"words": current_words},
            "globalPath": raw,
            "corroborated": new | {"words": sum(map(len, words.values())), "partialWords": sum(map(len, partial.values()))},
            "commonLabeled": len(shared),
            "commonCurrentMaeMs": round(mean(abs(old["errorsMs"][i]) for i in shared)) if shared else None,
            "commonGlobalMaeMs": round(mean(abs(new["errorsMs"][i]) for i in shared)) if shared else None,
            "commonRawLabeled": len(raw_shared),
            "commonRawCurrentMaeMs": round(mean(abs(old["errorsMs"][i]) for i in raw_shared)) if raw_shared else None,
            "commonRawGlobalMaeMs": round(mean(abs(raw["errorsMs"][i]) for i in raw_shared)) if raw_shared else None,
            "newCorroboratedLines": sorted(int(i) for i in proposals.keys() - current.keys()),
            "anchorLines": sorted(anchors), "verifiedReferenceOnsets": references,
            "lyricText": [text for _, _, text in lines], "estimatedLines": estimates,
            "corroboratedLines": proposals, "corroboratedWords": words, "partialWords": partial,
            "turns": [{"line": turn.line, "speaker": turn.speaker, "estimate": paths[0].get(i)}
                      for i, turn in enumerate(turns)],
        }
        if anchors:
            blind_path = decode_sequence((mix + residual) * .5, activity, turns, vocab, blank, hop, {})
            blind, _, _, _ = compare_paths([blind_path, {}, {}], turns, offset, duration)
            entry["withoutSoftAnchors"] = blind
        print(song["title"], entry["current"], entry["globalPath"], entry["corroborated"], flush=True)
    write_json(Path(".cache/lyrics-global-pilot.json"), report)


if __name__ == "__main__":
    main()
