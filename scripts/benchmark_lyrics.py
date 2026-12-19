"""Compare offline lyric candidates without modifying any Album Manager draft."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import mean

import numpy as np

from .align_ctc import HebrewCTC, acoustic_candidates, anchors, consensus, recognition, review_proposals, views
from .align_lines import align_lyrics, lexical_tokens
from .align_words import WordAligner
from .album_manager_data import CatalogDraft


def candidate_onsets(found, lines):
    """Report first-word times only for lines with substantial exact recognition."""
    return {str(i): hits[0][1] for i, hits in found.items()
            if hits[0][0] == 0 and len(hits) >= max(2, len(lexical_tokens(lines[i][2])) / 2)
            and hits[-1][2] - hits[0][1] < 25}


def main():
    """Run a local read-only pilot and score independently labeled line onsets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("songs", nargs="+")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--hebrew-whisper", type=Path)
    parser.add_argument("--hebrew-ctc", type=Path)
    parser.add_argument("--stems", type=Path)
    parser.add_argument("--references", type=Path, default=Path("tests/lyrics-onsets.json"),
                        help="JSON mapping song IDs and zero-based cue IDs to backing-clock onsets")
    parser.add_argument("--output", type=Path, default=Path(".cache/lyrics-pilot.json"))
    args = parser.parse_args()
    general = WordAligner(args.device)
    from faster_whisper import WhisperModel
    hebrew = WhisperModel(str(args.hebrew_whisper.resolve()), device=args.device,
                          compute_type="int8_float16" if args.device == "cuda" else "int8",
                          local_files_only=True) if args.hebrew_whisper else None
    ctc = HebrewCTC(args.hebrew_ctc, args.device) if args.hebrew_ctc else None
    draft = CatalogDraft()
    source = json.loads(Path("corrections/invarbeat-new-lyrics.json").read_text(encoding="utf-8-sig"))
    labels = json.loads(args.references.read_text(encoding="utf-8-sig"))
    results = {}
    for song_id in args.songs:
        song = next(song for song in draft.songs if song["id"] == song_id)
        if song["title"] in source:
            lyrics = [t for t in source[song["title"]].splitlines() if t.strip()]
        else:
            lyrics = [row[2] for row in draft.lyrics(song)]
        lines = [[None, None, text] for text in lyrics]
        he = len(re.findall(r"[\u05D0-\u05EA]", " ".join(lyrics))) > len(re.findall(r"[A-Za-z]", " ".join(lyrics)))
        original, backing = (draft.path(song[role]["url"]) for role in ("original", "back"))
        offset = song.get("offset")
        result = results[song_id] = {"lines": len(lines), "methods": {}}
        methods = result["methods"]
        print(song_id, len(lines), flush=True)
        baseline = align_lyrics(general, original, backing, offset, lines)
        methods["baseline"] = {"onsets": {str(r["line"]): r["originalProposal"][0]
                                         for r in baseline["review"] if r["originalProposal"]},
                               "review": baseline["review"]}
        audio_views = dict(views(original, backing, offset))
        if args.stems and (stem := args.stems / f"{song_id}.npy").is_file():
            audio_views["demucs"] = np.load(stem, allow_pickle=False)
        candidates, matches = defaultdict(list), defaultdict(list)
        for view, samples in audio_views.items():
            frames = ctc.emissions(samples) if ctc and he else None
            models = {"general": general.model}
            if he and hebrew is not None:
                models["hebrew"] = hebrew
            for name, model in models.items():
                heard = recognition(model, samples, "he" if he else "en")
                found = anchors(lines, heard)
                key = f"{name}:{view}"
                methods[key] = {"onsets": candidate_onsets(found, lines), "hits": dict(found),
                                "heard": heard}
                if frames is not None:
                    full, local = acoustic_candidates(ctc, frames, lines, found, include_global=name == "general")
                    matches[view].append(found)
                    candidates[view].append(local)
                    if name == "general":
                        candidates[view].append(full)
                    for kind, rows in (("full", full), ("local", local)):
                        if kind == "full" and name != "general":
                            continue
                        # Measure only acoustically supported first words.
                        methods[f"ctc:{kind}:{key}"] = {"onsets": {str(i): row[0][0] for i, row in rows.items()
                                                                  if row[0][2] >= .35 and mean(w[2] for w in row) >= .40},
                                                       "words": rows}
        for alternate in ("residual", "demucs"):
            if alternate not in candidates:
                continue
            confirmed = consensus(candidates, matches["mix"] + matches[alternate], len(lines), alternate)
            review = review_proposals(lines, confirmed, song["original"]["duration"],
                                      offset, song["back"]["duration"])
            methods[f"ctc:consensus:{alternate}"] = {
                "onsets": {str(row["line"]): row["originalProposal"][0] for row in review["review"]
                           if row["reason"] == "automated proposal; review required"},
                "wordProposals": sum(map(len, review["words"].values())),
                "review": review["review"],
            }
        for name, row in methods.items():
            onsets = row["onsets"]
            references = labels.get(song_id, {})
            errors = {i: round((onsets[i] - offset - t) * 1000)
                      for i, t in references.items() if i in onsets and offset is not None}
            row["accuracy"] = {"labeled": len(references), "measured": len(errors),
                               "maeMs": round(mean(map(abs, errors.values()))) if errors else None}
            row["signedOnsetErrorsMs"] = errors
            print(name, len(onsets), row["accuracy"], flush=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
