"""Score actual displayed starts and swept time against audio review landmarks."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np

from .album_manager_data import load_json
from .align_lines import indexed_words


def measure(ref, labels):
    """Measure every marked slot. Reject missing predictions instead of dropping them."""
    spans = {i: {slot: (a, b) for field in ("estimatedWords", "words")
                 for slot, a, b, *_ in ref.get(field, {}).get(str(i), [])}
             for i in range(len(ref["lines"]))}
    result = {"entrance": {}, "lexical": {}, "word": {}}
    for key, time in labels["onsets"].items():
        i = int(key)
        first = indexed_words(ref["lines"][i][2])[0][0]
        # The old renderer starts at the first display slot, including a
        # speaker label. Also report the first actual lexical slot.
        for metric, slot in (("entrance", min(spans[i])), ("lexical", first)):
            result[metric][key] = round((spans[i][slot][0] - time)*1000)
    for key, time in labels["words"].items():
        i, j = map(int, key.split("."))
        result["word"][key] = round((spans[i][j][0] - time)*1000)
    # Measure the union, so simultaneous singers do not count twice.
    swept = sorted(span for row in spans.values() for span in row.values())
    leak = 0.
    for left, right in labels["rests"]:
        for a, b in swept:
            leak += max(0, min(b, right)-max(a, left))
            left = max(left, b)
    result["sweepSeconds"] = round(leak, 3)
    return result


def summary(rows):
    """Report absolute errors in milliseconds and total swept seconds in rest windows."""
    result = {}
    for name in ("entrance", "lexical", "word"):
        errors = np.abs([e for row in rows for e in row[name].values()])
        if len(errors):
            result[name] = dict(n=len(errors), mae=round(float(errors.mean()), 1),
                                p90=round(float(np.percentile(errors, 90))), worst=int(errors.max()),
                                within200=int((errors <= 200).sum()))
    result["sweepSeconds"] = round(sum(row["sweepSeconds"] for row in rows), 3)
    return result


def main():
    """Compare a directory of candidate references with the private v1.6.0 commit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refs", type=Path, default=Path("public/songs"))
    parser.add_argument("--baseline", default="37a9cca")
    parser.add_argument("--controls", action="store_true")
    parser.add_argument("--english", action="store_true")
    args = parser.parse_args()
    audit = load_json(Path("tests/lyric-audit.json"))
    if args.english:
        audit = load_json(Path("tests/lyric-english-audit.json"))
    if args.controls:
        audit = {k: dict(onsets=v, words={}, rests=[]) for k, v in load_json(Path("tests/lyrics-onsets.json")).items()}
    before, after = [], []
    for sid, labels in audit.items():
        ref = load_json(args.refs / (sid+".json"))
        old = json.loads(subprocess.check_output(["git", "show", f"{args.baseline}:public/songs/{sid}.json"]))
        if [x[2] for x in ref["lines"]] != [x[2] for x in old["lines"]]:
            raise ValueError(f"Changed lyrics for {sid}")
        before.append(measure(old, labels))
        after.append(measure(ref, labels))
        print(sid, summary(before[-1:]), "->", summary(after[-1:]))
    print("Baseline", summary(before))
    print("Candidate", summary(after))
    print("Rest windows", sum(len(y["rests"]) for y in audit.values()),
          round(sum(b-a for y in audit.values() for a,b in y["rests"]), 3), "seconds")


if __name__ == "__main__":
    main()
