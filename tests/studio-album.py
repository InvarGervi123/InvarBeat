"""Optional offline integration rehearsal using the owner's recordings in a temporary empty catalog."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from scripts.studio_data import Studio, load_json, write_json, unpack

with TemporaryDirectory() as folder:
    root = Path(folder)
    public = root / "public"
    for name in ("catalog", "albums"):
        write_json(public / (name + ".json"), [])
    write_json(public / "site.json", dict(version=1, values={}, songs={}))
    write_json(public / "version.json", dict(version="0.0.0"))
    d = Studio(root / "studio", public)
    d.albums.append(dict(id="test", artist="Test", title="Rehearsal"))
    songs = load_json(Path("public/catalog.json"))
    archive = root / "test.zip"
    with ZipFile(archive, "w") as z:
        for index, song in enumerate((songs[0], next(s for s in songs if s.get("albumId")=="invarbeat-songs" and s.get("ref")))):
            title = "Track " + str(index)
            for role, label in (("original", ""), ("back", " instrumental")):
                z.write(Path("public" + song[role]["url"]), title + label + ".mp3")
            ref = load_json(Path("public" + song["ref"]))
            z.writestr(title + ".txt", "\n".join(line[2] for line in ref["lines"]))
    ids, skipped = d.ingest(unpack([("test.zip", archive)], root), "test")
    assert len(ids)==2 and not skipped
    d.persist()
    for sid in ids:
        song = d.song(sid)
        before = [row[2] for row in d.lyrics(song)]
        d.process(song)
        assert [row[2] for row in d.lyrics(song)] == before and d.word_timings(song)
        print(sid, d.reports[sid]["coverage"], len(before), "lines", len(d.word_timings(song)), "anchored rows", flush=True)
    d.validate()
    assert not d.ingest(unpack([("test.zip", archive)], root), "test")[0]
    print("Validated album, duplicate rejection, exact text and word timings.")
