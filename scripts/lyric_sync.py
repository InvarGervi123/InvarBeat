"""Private original-clock lyric sync sessions and explicit draft import."""

from copy import deepcopy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from threading import Event, RLock, Thread

from .album_manager_data import load_json, validate_cues, validate_words, write_json
from .align_words import merge_word_gaps


def sync_source(song):
    """Identify the audio pair and clock used to produce a review report."""
    return {"original": song.get("original", {}).get("url"), "back": song.get("back", {}).get("url"),
            "offset": song.get("offset") if song.get("ref") else None}


def review_lines(draft, song, lyrics):
    """Load one compatible proposal per source line, on the original clock."""
    identity = sync_source(song)
    baseline = next((s for s in draft.baseline[1] if s["id"] == song["id"]), {})
    found = {}
    folder = draft.folder / "reviews"
    for ending in (".ctc-gaps.json", ".ctc.json", ".json"):
        path = folder / (song["id"] + ending)
        if not path.exists():
            continue
        try:
            report = load_json(path)
        except (OSError, ValueError):
            continue
        if report.get("source", sync_source(baseline)) != identity:
            continue
        if [row[2] for row in report.get("lines", [])] != lyrics:
            continue
        for row in report.get("review", []):
            span = row.get("originalProposal")
            if span and 0 <= span[0] < span[1] <= song["original"]["duration"]:
                found.setdefault(str(row["line"]), span)
    return found


class LyricSync:
    """Save reviewed and partially marked lines independently of the catalog draft."""

    def __init__(self, draft, song, *, align=True):
        if not song.get("original"):
            raise ValueError("Import an original recording first. / יש לייבא הקלטה מקורית.")
        self.source = sync_source(song)
        self.audio = draft.path(self.source["original"]).resolve()
        if not self.audio.is_file():
            raise ValueError("The original recording is missing. / ההקלטה המקורית חסרה.")
        self.duration = song["original"]["duration"]
        self.title = song["title"]
        rows = draft.lyrics(song)
        self.lyrics = [row[2] for row in rows]
        if not self.lyrics:
            raise ValueError("Import lyrics first. / יש לייבא מילות שיר.")
        signature = json.dumps([song["id"], self.source["original"], self.lyrics], ensure_ascii=False)
        self.path = draft.folder / "sync" / (sha256(signature.encode("utf8")).hexdigest() + ".json")
        self.lock = RLock()
        self.proposals = review_lines(draft, song, self.lyrics)
        self.draft_times = {}
        offset = self.source["offset"]
        for i, (a, b, _) in enumerate(rows):
            if offset is not None and a is not None and b is not None:
                x, y = round(a + offset, 3), round(b + offset, 3)
                if 0 <= x < y <= self.duration:
                    self.draft_times[str(i)] = [x, y]
        self.data = load_json(self.path) if self.path.exists() else {
            "cursor": 0, "playhead": 0, "timings": {}, "wordResults": {}, "undo": [],
        }
        if self.data.get("wordSource") != self.source:
            self.data["wordResults"] = {}
            self.data["wordSource"] = self.source
        self.working = False
        self.word_error = ""
        self.wake, self.closed = Event(), Event()
        self.worker = None
        if align:
            backing = draft.path(self.source["back"]) if offset is not None and self.source["back"] else None
            aligner = SyncWords(self.audio, backing, offset, draft.folder.parent / "lyrics-ctc-frames")
            self.worker = Thread(target=self._align, args=(aligner,), daemon=True)
            self.worker.start()
            self.wake.set()

    def close(self):
        """Stop scheduling word alignment when Album Manager closes the workspace."""
        with self.lock:
            self.closed.set()
            self.wake.set()

    def _save(self):
        write_json(self.path, self.data)

    def state(self):
        """Return a browser-safe snapshot without source file paths or undo payloads."""
        with self.lock:
            return deepcopy({
                **{k: v for k, v in self.data.items() if k not in ("undo", "wordSource")},
                "title": self.title, "lyrics": self.lyrics, "duration": self.duration,
                "proposals": self.proposals, "draftTimes": self.draft_times,
                "canUndo": bool(self.data["undo"]), "working": self.working, "wordError": self.word_error,
                "canApply": self.source["offset"] is not None,
            })

    def _time(self, value):
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= self.duration:
            raise ValueError("time")
        return min(round(value, 3), self.duration)

    def action(self, message):
        """Apply one validated workspace action and persist it before acknowledging."""
        with self.lock:
            if self.closed.is_set():
                raise ValueError("closed")
            before = deepcopy(self.data)
            op = message.get("op")
            cursor = self.data["cursor"]
            key = str(cursor)
            timings = deepcopy(self.data["timings"])
            changed = False
            if op == "cursor":
                cursor = message.get("index")
                if type(cursor) is not int or not 0 <= cursor < len(self.lyrics):
                    raise ValueError("line")
            elif op == "playhead":
                self.data["playhead"] = self._time(message.get("time"))
            elif op == "undo":
                if self.data["undo"]:
                    old = self.data["undo"].pop()
                    timings, cursor = old["timings"], old["cursor"]
                    changed = True
            elif op == "retry":
                self.data["wordResults"] = {}
                self.word_error = ""
                changed = True
            elif op in ("stamp", "end", "set", "clear", "accept"):
                if op == "stamp":
                    start = self._time(message.get("time"))
                    previous = timings.get(str(cursor - 1))
                    if previous and previous[1] is None:
                        timings[str(cursor - 1)] = [previous[0], start]
                    end = timings.get(key, [None, None])[1]
                    timings[key] = [start, end if end is not None and end > start else None]
                    cursor = min(cursor + 1, len(self.lyrics) - 1)
                elif op == "end":
                    target = key if key in timings else str(cursor - 1)
                    if target not in timings:
                        raise ValueError("start")
                    timings[target] = [timings[target][0], self._time(message.get("time"))]
                elif op == "set":
                    timings[key] = [self._time(message.get("start")), self._time(message.get("end"))]
                elif op == "accept":
                    source = self.proposals if message.get("source") == "proposal" else self.draft_times
                    if key not in source:
                        raise ValueError("line")
                    timings[key] = source[key]
                else:
                    timings.pop(key, None)
                previous_start, previous_end = -1, 0
                for _, (start, end) in sorted(timings.items(), key=lambda item: int(item[0])):
                    if start <= previous_start or start < previous_end or (end is not None and start >= end):
                        raise ValueError("order")
                    previous_start, previous_end = start, end if end is not None else start
                if timings != self.data["timings"]:
                    self.data["undo"].append({"timings": self.data["timings"], "cursor": self.data["cursor"]})
                    self.data["undo"] = self.data["undo"][-40:]
                    changed = True
            else:
                raise ValueError("action")
            self.data["cursor"], self.data["timings"] = cursor, timings
            if changed:
                self.data["wordResults"] = {k: row for k, row in self.data["wordResults"].items()
                                            if row["bounds"] == timings.get(k)}
            if self.data != before:
                try:
                    self._save()
                except OSError:
                    self.data = before
                    raise
            if changed:
                self.wake.set()
            return self.state()

    def _align(self, aligner):
        while not self.closed.is_set():
            self.wake.wait()
            self.wake.clear()
            if self.closed.wait(.7):
                return
            with self.lock:
                pending = {i: span for i, span in self.data["timings"].items()
                           if span[1] is not None and i not in self.data["wordResults"]}
                self.working = bool(pending)
            if not pending:
                continue
            try:
                result, error = aligner(pending, self.lyrics)
                with self.lock:
                    if self.closed.is_set():
                        return
                    self.data["wordResults"].update({i: row for i, row in result.items()
                                                     if self.data["timings"].get(i) == row["bounds"]})
                    self.word_error = error
                    self._save()
            except Exception as exc:
                with self.lock:
                    self.word_error = str(exc)
            finally:
                with self.lock:
                    self.working = False

    def apply(self, draft, song):
        """Copy confirmed cuts and supported words into the draft's verified backing clock."""
        with self.lock:
            current = draft.lyrics(song)
            if self.source != sync_source(song) or self.lyrics != [row[2] for row in current]:
                raise ValueError("The song changed. Reopen Lyrics Sync. / השיר השתנה. יש לפתוח את הסנכרון מחדש.")
            offset = self.source["offset"]
            if offset is None or not self.source["back"]:
                raise ValueError("Generate a verified audio pair first. / יש לאמת את זוג ההקלטות תחילה.")
            duration = song["back"]["duration"]
            updated = deepcopy(current)
            words = draft.word_timings(song)
            count = 0
            for key, (a, b) in self.data["timings"].items():
                if b is None:
                    continue
                i = int(key)
                start, end = round(a - offset, 3), round(b - offset, 3)
                if not 0 <= start < end <= duration:
                    raise ValueError(f"Line {i + 1} falls outside the backing recording. / השורה מחוץ לטווח הפלייבק.")
                updated[i][:2] = [start, end]
                original_words = self.data["wordResults"].get(key, {}).get("words", [])
                retained = [w for w in words.get(key, []) if start <= w[1] < w[2] <= end]
                fresh = [[slot, round(u - offset, 3), round(v - offset, 3)] for slot, u, v in original_words]
                merged = merge_word_gaps(retained, fresh)
                if merged:
                    words[key] = merged
                else:
                    words.pop(key, None)
                count += 1
            if not count:
                raise ValueError("Confirm at least one line first. / יש לאשר לפחות שורה אחת.")
            metadata = draft.timing_metadata(song, updated, words)
            timed = [i for i, row in enumerate(updated) if row[0] is not None and row[1] is not None]
            validate_cues([updated[i] for i in timed], duration,
                          [j for j, i in enumerate(timed) if i in metadata.get("vocalOnly", [])])
            validate_words(words, updated, duration)
            song_id = song["id"]
            old_cues, old_words = draft.cues.get(song_id), draft.word_drafts.get(song_id)
            draft.cues[song_id] = updated
            draft.word_drafts[song_id] = {"lines": updated, "words": words, **metadata}
            try:
                draft.persist()
            except OSError:
                for mapping, old in ((draft.cues, old_cues), (draft.word_drafts, old_words)):
                    if old is None:
                        mapping.pop(song_id)
                    else:
                        mapping[song_id] = old
                raise
            return count


def _model_location(variable, repo, weights):
    """Find an explicitly configured model or an already downloaded HF snapshot."""
    if configured := os.environ.get(variable):
        path = Path(configured)
        return path if (path / weights).is_file() else None
    cache = Path(os.environ.get("HF_HUB_CACHE", Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub"))
    snapshots = cache / ("models--" + repo.replace("/", "--")) / "snapshots"
    return next((path.parent for path in sorted(snapshots.glob("*/" + weights))), None)


class SyncWords:
    """Run the existing offline aligners inside confirmed line windows only."""

    def __init__(self, original, backing, offset, cache):
        self.original, self.backing, self.offset, self.cache = original, backing, offset, cache
        self.ctc = self.frames = self.whisper = None

    def __call__(self, pending, lyrics):
        from .align_global import lyric_turns
        from .lyric_estimates import estimate_words

        results, error = {}, ""
        lines = [[*span, lyrics[int(i)]] for i, span in pending.items()]
        slots = {}
        for turn in lyric_turns(lines):
            row = slots.setdefault(turn.line, {})
            for i, token in turn.words:
                row[i] = row.get(i, "") + token
        tokens = {i: sorted(row.items()) for i, row in slots.items()}
        acoustic = {}
        if self.backing and self.offset is not None:
            try:
                acoustic = self._acoustic(lines, tokens)
            except Exception as exc:
                error = str(exc)
        for j, (key, span) in enumerate(pending.items()):
            known = acoustic.get(str(j), [])
            original_words = lines[j][2].split()
            spoken = list(dict.fromkeys(i for i, _ in tokens.get(j, [])))
            dense_index = {slot: position for position, slot in enumerate(spoken)}
            dense = [[dense_index[i], a, b] for i, a, b in known]
            compact = " ".join(original_words[i] for i in spoken)
            estimated = estimate_words([[*span, compact]], {"0": dense}, span[1]).get("0", [])
            guessed = [[spoken[i], a, b] for i, a, b in estimated
                       if not any(a < word[2] and word[1] < b for word in known)]
            results[key] = {"bounds": span, "words": known, "estimates": guessed}
        return results, error

    def _acoustic(self, lines, tokens):
        from .align_ctc import HebrewCTC, views
        from .align_words import WordAligner
        from .lyric_gap_recovery import _fitted_words

        device = os.environ.get("INVARBEAT_ALIGN_DEVICE", "cpu")
        ctc_path = _model_location("INVARBEAT_HEBREW_CTC_PATH", "imvladikon/wav2vec2-xls-r-300m-hebrew", "model.safetensors")
        whisper_path = _model_location("WHISPER_PATH", "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "model.bin")
        result, other = {}, []
        for j, (a, b, _) in enumerate(lines):
            row = tokens.get(j, [])
            if not row:
                continue
            hebrew = all("\u05d0" <= c <= "\u05ea" for _, word in row for c in word)
            if hebrew and ctc_path:
                if self.ctc is None:
                    self.ctc = HebrewCTC(ctc_path, device)
                if self.frames is None:
                    self.frames = [self.ctc.cached_emissions(audio, self.cache)
                                   for _, audio in views(self.original, self.backing, self.offset)]
                if len(self.frames) == 2:
                    fitted, _ = _fitted_words(self.ctc, self.frames, [word for _, word in row], a, b, 0)
                    result[str(j)] = [[row[k][0], x, y] for k, (x, y) in (fitted or {}).items()]
            if not result.get(str(j)) and whisper_path and a - self.offset >= 0:
                other.append((j, [a - self.offset, b - self.offset, " ".join(w for _, w in row)]))
        if other:
            if self.whisper is None:
                self.whisper = WordAligner(device, model_path=whisper_path, local_files_only=True)
            spans = self.whisper.align(self.original, self.backing,
                                       {"offset": self.offset, "lines": [line for _, line in other]})
            for key, spans_for_line in spans.items():
                j = other[int(key)][0]
                a, b, _ = lines[j]
                result[str(j)] = [[tokens[j][k][0], round(x + self.offset, 3), round(y + self.offset, 3)]
                                  for k, x, y in spans_for_line if a <= x + self.offset < y + self.offset <= b]
        return result
