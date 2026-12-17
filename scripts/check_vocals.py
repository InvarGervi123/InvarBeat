"""Replay the shipped recording's aligned vocal estimate through the scorer."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from import_album import RATE, decode, isolate


def run():
    """Evaluate one catalog id, or every reference, without transcription."""
    parser = argparse.ArgumentParser()
    parser.add_argument("id", nargs="?", default="cc7d6a60dd98")
    parser.add_argument("--diagnostics", action="store_true", help="Compare live gating, octave differences and timing shifts")
    args = parser.parse_args()
    songs = json.loads(Path("public/catalog.json").read_text(encoding="utf8"))
    selected = [song for song in songs if args.id in ("all", song["id"]) and "ref" in song]
    if not selected:
        parser.error("unknown karaoke song ID")
    for song in selected:
        ref_file = Path("public" + song["ref"])
        reference = json.loads(ref_file.read_text(encoding="utf8"))
        master, backing = (
            decode(Path("public" + song[role]["url"]).read_bytes())
            for role in ("original", "back")
        )
        voice = isolate(master, backing, round(reference["offset"] * RATE))
        with tempfile.TemporaryDirectory() as folder:
            notes = Path(folder) / "notes.json"
            notes.write_text(json.dumps(reference["pitch"]), encoding="utf8")
            output = subprocess.check_output(
                ["node", "scripts/review_pitch.mjs", str(notes), "--diagnostics" if args.diagnostics else "--validate"],
                input=voice.astype("<f4").tobytes(),
            )
        print(song["title"], json.loads(output), flush=True)


if __name__ == "__main__":
    run()

