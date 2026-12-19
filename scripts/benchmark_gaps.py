"""Test bounded CTC against held-out onsets and replay saved album reviews."""

import argparse
from pathlib import Path
from statistics import mean

from .album_manager_data import CatalogDraft, load_json, lyric_rows, validate_words, write_json
from .align_ctc import HebrewCTC, views
from .align_lines import clean, lexical_tokens
from .lyric_gap_recovery import recover_gaps


def control(model, frames, lines, labels, offset, duration, *, radius=1):
    """Hide each labeled cue and test deliberately wrong phrases in the same window."""
    errors, wrong, wrong_total, tested = {}, [], 0, 0
    transcripts = {tuple(map(clean, lexical_tokens(text))): text for _, _, text in lines}
    for cue, reference in labels.items():
        i = int(cue)
        if i - radius < 0 or i + radius >= len(lines):
            continue
        tested += 1
        context = [list(lines[j]) for j in (i - radius, i, i + radius)]
        seed = {"lines": context, "review": [{"reason": "existing timing retained"} for _ in context], "words": {}}
        _, _, text = context[1]
        distractors = {row[2] for row in lines[i-radius+1:i+radius] if row[2] != text}
        for transcript in transcripts.values():
            if transcript in distractors:
                continue
            context[1] = [None, None, transcript]
            result = recover_gaps(model, frames, seed, offset, duration)
            predicted = result["lines"][1][0]
            if transcript == text:
                if predicted is not None:
                    errors[cue] = round((predicted - reference) * 1000)
            else:
                wrong_total += 1
                if predicted is not None:
                    wrong.append({"line": i, "substitute": transcript, "onset": predicted})
    return {"labeled": len(labels), "bounded": tested, "measured": len(errors),
            "maeMs": round(mean(map(abs, errors.values()))) if errors else None,
            "signedOnsetErrorsMs": errors, "wrongPhrasesAccepted": len(wrong),
            "wrongPhrasesTested": wrong_total, "wrongPhrases": wrong}


def main():
    """Benchmark a held-out Hebrew control and optionally generate unpublished album reviews."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--album", action="store_true")
    args = parser.parse_args()
    draft = CatalogDraft()
    model = HebrewCTC(args.model, args.device)
    cache = Path(".cache/lyrics-ctc-frames")
    reviews = draft.folder / "reviews"
    summary = {}
    for song in draft.songs:
        song_id = song["id"]
        is_control = song_id == "f7977cf48f93"
        if not is_control and not (args.album and song.get("albumId") == "invarbeat-songs"):
            continue
        if is_control:
            seed = None
        else:
            seed = load_json(reviews / f"{song_id}.ctc.json")
            supplied = lyric_rows(Path("corrections/invarbeat-new-lyrics.json"), song["title"])
            if [line[2] for line in seed["lines"]] != [line[2] for line in supplied]:
                raise ValueError(f"{song_id} review lyrics differ from the supplied lyrics")
        offset = song.get("offset") if song.get("ref") else None
        if offset is None:
            summary[song_id] = {"before": seed["matched"], "after": seed["matched"],
                                "unmatched": seed["unmatched"], "reason": "unverified backing offset"}
            continue
        original, backing = (draft.path(song[role]["url"]) for role in ("original", "back"))
        frames = [model.cached_emissions(audio, cache) for _, audio in views(original, backing, offset)]
        duration = song["back"]["duration"]
        if is_control:
            released = load_json(draft.path(song["ref"]))
            labels = load_json(Path("tests/lyrics-onsets.json"))[song_id]
            summary[song_id] = control(model, frames, released["lines"], labels, offset, duration)
            summary[song_id]["widerWindow"] = control(model, frames, released["lines"], labels,
                                                       offset, duration, radius=2)
            print(song_id, summary[song_id], flush=True)
            continue
        result = recover_gaps(model, frames, seed, offset, duration)
        validate_words(result["words"], result["lines"], duration)
        validate_words(result["estimatedWords"], result["lines"], duration)
        validate_words(result["partialWords"], result["lines"], duration)
        assert all(result["lines"][i] == cue for i, cue in enumerate(seed["lines"]) if cue[0] is not None)
        assert all(word in result["words"][i] for i, row in seed["words"].items() for word in row)
        summary[song_id] = {"before": seed["matched"], "after": result["matched"], "unmatched": result["unmatched"],
                            "acousticWords": sum(map(len, result["words"].values())),
                            "recoveredWords": sum(map(len, result["recoveredWords"].values())),
                            "partialWords": sum(map(len, result["partialWords"].values())),
                            "estimatedWords": sum(map(len, result["estimatedWords"].values())),
                            "diagnostics": result["gapRecovery"]}
        write_json(reviews / f"{song_id}.ctc-gaps.json", result)
        print(song_id, summary[song_id], flush=True)
    write_json(reviews / "ctc-gap-summary.json", summary)


if __name__ == "__main__":
    main()
