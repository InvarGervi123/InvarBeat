"""Tk desktop editor for the private InvarBeat catalog."""

import argparse
from datetime import date
import json
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser

from .album_manager_data import CatalogDraft, git, load_json, lyric_rows, parse_cues


class AlbumManager:
    """A local draft editor. Git publishing is only reachable after confirmation."""

    def __init__(self, root, album_id=None):
        self.root = root
        self.draft = CatalogDraft()
        self.album = None
        self.song = None
        self.close_sync = None
        self.events = Queue()
        self.busy = False
        self.status = tk.StringVar(value="Save edits to the local draft before selecting another item.")
        root.title("InvarBeat · Album Manager")
        root.geometry("1000x730")
        root.minsize(750, 530)
        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=12, pady=10)
        albums = ttk.Frame(tabs, padding=10)
        songs = ttk.Frame(tabs, padding=10)
        tabs.add(albums, text="Albums")
        tabs.add(songs, text="Songs")
        self.album_list, album_form = self.pane(albums, self.select_album)
        self.song_list, song_form = self.pane(songs, self.select_song)
        self.album_name = self.field(album_form, "Album title", 0)
        self.album_artist = self.field(album_form, "Album artist credit", 1)
        self.artwork = tk.StringVar()
        ttk.Label(album_form, textvariable=self.artwork).grid(row=2, column=1, sticky="w")
        self.buttons(album_form, 3, [
            ("Choose artwork", self.choose_art), ("Clear artwork", lambda: self.artwork.set("")),
            ("Save album", self.save_album), ("Preview", self.preview_album),
            ("New album", self.new_album), ("Delete album", self.delete_album),
        ])
        self.title = self.field(song_form, "Song title", 0)
        self.artist = self.field(song_form, "Song artist credit", 1)
        ttk.Label(song_form, text="Album").grid(row=2, column=0, sticky="w")
        self.album_choice = ttk.Combobox(song_form, state="readonly")
        self.album_choice.grid(row=2, column=1, sticky="ew", pady=4)
        self.track = {}
        self.track_names = {}
        for row, (role, label) in enumerate((("original", "Original"), ("back", "Instrumental")), 3):
            self.track_names[role] = tk.StringVar()
            ttk.Label(song_form, text=label).grid(row=row, column=0, sticky="w")
            controls = ttk.Frame(song_form)
            controls.grid(row=row, column=1, sticky="ew")
            ttk.Button(controls, text="Choose file", command=lambda key=role: self.choose_audio(key)).pack(side="left")
            ttk.Button(controls, text="Clear", command=lambda key=role: self.set_track(key, None)).pack(side="left")
            ttk.Label(controls, textvariable=self.track_names[role], width=34).pack(side="left", padx=5)
        ttk.Label(song_form, text="Lyrics · start seconds, end seconds, text (separated by tabs)").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(12, 2)
        )
        self.lyrics = tk.Text(song_form, height=12, wrap="none", undo=True, exportselection=False)
        self.lyrics.grid(row=6, column=0, columnspan=2, sticky="nsew")
        song_form.rowconfigure(6, weight=1)
        self.buttons(song_form, 7, [
            ("Import lyrics", self.import_lyrics), ("Save song", self.save_song),
            ("Generate pitch + alignment", self.generate), ("Preview", self.preview),
        ])
        self.buttons(song_form, 8, [("New song", self.new_song), ("Remove song", self.delete_song),
                                    ("Align lyrics", self.align_untimed), ("Align words", self.align_words), ("Edit word times", self.edit_word_times)])
        self.buttons(song_form, 9, [("Auto-sync full song / סנכרון אוטומטי מלא", self.auto_sync),
                                    ("Lyrics Sync / סנכרון מילים", self.sync_lyrics)])
        bottom = ttk.Frame(root, padding=(12, 0, 12, 10))
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Validate draft", command=self.safe(self.validate)).pack(side="left")
        ttk.Button(bottom, text="Publish…", command=self.safe(self.publish)).pack(side="left", padx=6)
        ttk.Label(bottom, textvariable=self.status, wraplength=650).pack(side="left", padx=8)
        self.refresh()
        album = next((a for a in self.draft.albums if a["id"] == album_id), None)
        self.load_album(album or (self.draft.albums[0] if self.draft.albums else None))
        song = next((s for s in self.draft.songs if album and s.get("albumId") == album_id), None)
        self.load_song(song or (self.draft.songs[0] if self.draft.songs else None))
        if song:
            tabs.select(songs)
            self.refresh()
            self.song_list.see(self.song_list.curselection()[0])
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def close(self):
        """Allow an in-progress build or Git write to finish before closing."""
        if self.busy:
            self.status.set("Wait for the current operation to finish before closing.")
        else:
            if self.close_sync:
                self.close_sync()
            self.root.destroy()

    def pane(self, parent, select):
        """Create a scrollable item list beside the corresponding form."""
        left = ttk.Frame(parent)
        left.pack(side="left", fill="y", padx=(0, 10))
        listing = tk.Listbox(left, width=27, exportselection=False)
        scroll = ttk.Scrollbar(left, orient="vertical", command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(side="left", fill="y", expand=True)
        scroll.pack(side="right", fill="y")
        listing.bind("<<ListboxSelect>>", self.safe(lambda: select(listing.curselection())))
        form = ttk.Frame(parent)
        form.pack(side="left", expand=True, fill="both")
        form.columnconfigure(1, weight=1)
        return listing, form

    @staticmethod
    def field(parent, label, row):
        """Return a string variable bound to a labeled input."""
        var = tk.StringVar()
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew", pady=4)
        return var

    def buttons(self, parent, row, actions):
        """Keep form actions grouped together."""
        group = ttk.Frame(parent)
        group.grid(row=row, column=0, columnspan=2, sticky="w", pady=5)
        for title, action in actions:
            ttk.Button(group, text=title, command=self.safe(action)).pack(side="left", padx=2)

    def safe(self, action):
        """Route local input errors to the UI and avoid editing during background work."""
        def run(*_):
            if self.busy:
                return
            try:
                action()
            except Exception as exc:
                messagebox.showerror("InvarBeat", str(exc), parent=self.root)
        return run

    def background(self, work, done):
        """Run CPU or Git work off the UI thread. Only Tk's thread updates widgets."""
        self.busy = True

        def worker():
            try:
                self.events.put((done, work(), None))
            except Exception as exc:
                self.events.put((done, None, str(exc)))

        Thread(target=worker, daemon=True).start()

    def poll(self):
        """Dispatch a completed background action to the owning window."""
        try:
            done, result, error = self.events.get_nowait()
        except Empty:
            pass
        else:
            self.busy = False
            if error:
                self.status.set("Operation failed.")
                messagebox.showerror("InvarBeat", error, parent=self.root)
            else:
                self.safe(lambda: done(result))()
        self.root.after(100, self.poll)

    def refresh(self):
        """Refresh the lists and preserve selection by stable ID."""
        for listing, rows, active in (
            (self.album_list, self.draft.albums, self.album),
            (self.song_list, self.draft.songs, self.song),
        ):
            listing.delete(0, tk.END)
            for index, row in enumerate(rows):
                listing.insert(tk.END, row["title"])
                if row is active:
                    listing.selection_set(index)
        choices = ["Single (no album)"] + [album["title"] for album in self.draft.albums]
        self.album_choice["values"] = choices
        if self.song:
            self.choose_album_id(self.song.get("albumId"))

    def choose_album_id(self, album_id):
        """Map the position in the combobox to an album ID, including duplicate names."""
        self.album_choice.current(next(
            (i for i, album in enumerate(self.draft.albums, 1) if album["id"] == album_id), 0
        ))

    def select_album(self, indices):
        if indices:
            self.load_album(self.draft.albums[indices[0]])

    def select_song(self, indices):
        if indices:
            self.load_song(self.draft.songs[indices[0]])

    def load_album(self, album):
        self.album = album
        data = album or {}
        self.album_name.set(data.get("title", ""))
        self.album_artist.set(data.get("artist", ""))
        self.artwork.set(data.get("artwork", ""))

    def new_album(self):
        self.album_list.selection_clear(0, tk.END)
        self.load_album(None)

    def choose_art(self):
        name = filedialog.askopenfilename(filetypes=[("Artwork / עטיפה", "*.png *.jpg *.jpeg *.webp *.svg")])
        if name:
            self.artwork.set(self.draft.import_asset(Path(name), artwork=True))

    def save_album(self):
        title, artist = self.album_name.get().strip(), self.album_artist.get().strip()
        if not title or not artist:
            raise ValueError("Enter the album title and artist credit.")
        if self.album is None:
            self.album = {"id": self.draft.new_id()}
            self.draft.albums.append(self.album)
        self.album.update(title=title, artist=artist)
        if self.artwork.get():
            self.album["artwork"] = self.artwork.get()
        else:
            self.album.pop("artwork", None)
        self.draft.persist()
        self.refresh()
        self.status.set("Album saved to draft.")

    def preview_album(self):
        self.save_album()
        webbrowser.open(self.draft.preview_album(self.album).resolve().as_uri())
        self.status.set("Opened local album preview.")

    def delete_album(self):
        if not self.album or not messagebox.askyesno("Delete album", "Delete this album from the draft? Its songs will become singles."):
            return
        for song in self.draft.songs:
            if song.get("albumId") == self.album["id"]:
                song.pop("albumId")
        self.draft.albums.remove(self.album)
        self.load_album(None)
        self.draft.persist()
        self.refresh()
        self.status.set("Album removed from draft.")

    def load_song(self, song):
        self.song = song
        data = song or {}
        self.title.set(data.get("title", ""))
        self.artist.set(data.get("artist", ""))
        self.choose_album_id(data.get("albumId"))
        for role in self.track_names:
            self.set_track(role, data.get(role))
        self.set_lyrics(self.draft.lyrics(song) if song else [])

    def new_song(self):
        self.song_list.selection_clear(0, tk.END)
        self.load_song(None)

    def set_track(self, role, track):
        self.track[role] = track
        self.track_names[role].set(track["name"] if track else "No file")

    def choose_audio(self, role):
        name = filedialog.askopenfilename(filetypes=[("Audio", "*.mp3 *.wav *.ogg *.flac")])
        if name:
            self.set_track(role, self.draft.import_asset(Path(name)))
            if not self.title.get():
                self.title.set(Path(name).stem)
                if index := self.album_choice.current():
                    self.artist.set(self.draft.albums[index - 1]["artist"])

    def set_lyrics(self, rows):
        self.lyrics.delete("1.0", tk.END)
        self.lyrics.insert("1.0", "\n".join("\t".join("" if item is None else str(item) for item in row) for row in rows))

    def import_lyrics(self):
        name = filedialog.askopenfilename(filetypes=[("Lyrics", "*.txt *.md *.tsv *.json")])
        if name:
            rows = lyric_rows(Path(name), self.title.get().strip())
            existing = parse_cues(self.lyrics.get("1.0", "end-1c"))
            if len(existing) == len(rows):
                for row, previous in zip(rows, existing):
                    if row[0] is None and row[2] == previous[2]:
                        row[:2] = previous[:2]
            self.set_lyrics(rows)
            self.status.set("Save, generate the pair and auto-sync. / יש לשמור, לאמת את הזוג ולסנכרן אוטומטית.")

    def save_song(self):
        title, artist = self.title.get().strip(), self.artist.get().strip()
        if not title or not artist or not any(self.track.values()):
            raise ValueError("Enter the song title, artist credit and at least one audio file.")
        rows = parse_cues(self.lyrics.get("1.0", "end-1c"))
        if self.song is None:
            self.song = {"id": self.draft.new_id(), "art": 9}
            self.draft.songs.append(self.song)
        previous = self.draft.lyrics(self.song)
        self.song.update(title=title, artist=artist)
        if self.album_choice.current() > 0:
            self.song["albumId"] = self.draft.albums[self.album_choice.current() - 1]["id"]
        else:
            self.song.pop("albumId", None)
        for role, audio in self.track.items():
            self.draft.change_audio(self.song, role, audio)
        if rows != previous:
            self.draft.cues[self.song["id"]] = rows
        self.draft.persist()
        self.refresh()
        self.status.set("Song saved to draft.")

    def delete_song(self):
        if not self.song or not messagebox.askyesno("Remove song", "Remove this song from the draft? Its source files are kept."):
            return
        self.draft.cues.pop(self.song["id"], None)
        self.draft.word_drafts.pop(self.song["id"], None)
        self.draft.songs.remove(self.song)
        self.load_song(None)
        self.draft.persist()
        self.refresh()
        self.status.set("Song removed from draft.")

    def generate(self):
        self.save_song()
        song = self.song
        self.status.set("Checking alignment and extracting pitch…")
        self.background(lambda: self.draft.generate(song), lambda _: self.status.set("Verified pitch reference saved to draft."))

    def align_words(self):
        """Keep expensive alignment off the desktop event loop."""
        self.save_song()
        song = self.song
        self.status.set("Aligning the saved lyrics against local audio…")
        self.background(lambda: self.draft.align_words(song), lambda count: self.status.set(f"Saved {count} supported word timings. Review before publishing."))

    def auto_sync(self):
        """Replace draft timings only when explicitly requested by the maintainer."""
        self.save_song()
        song = self.song
        if any(a is not None for a, _, _ in self.draft.lyrics(song)) and not messagebox.askyesno(
                "Auto-sync / סנכרון אוטומטי",
                "Replace existing line and word timings in this draft? / להחליף את תזמוני השורות והמילים בטיוטה?"):
            return
        self.status.set("Finding vocal entrances… / איתור התחלות שירה…")
        def done(result):
            if self.song is song:
                self.set_lyrics(result["lines"])
            n = len(result["words"].keys() | result["estimatedWords"].keys())
            total = len(result["lines"])
            self.status.set(f"Draft synced {n}/{total} lines. / סונכרנו {n}/{total} שורות בטיוטה.")
        self.background(lambda: self.draft.auto_sync(song), done)

    def align_untimed(self):
        """Stage uncertain timing proposals without blocking the desktop."""
        self.save_song()
        song = self.song
        self.status.set("Aligning supplied lyrics locally; this may take several minutes…")
        def done(result):
            self.set_lyrics(self.draft.lyrics(song))
            self.status.set("Review sparse matches or auto-sync the full song. / בדקו התאמות או סנכרנו את כל השיר.")
        self.background(lambda: self.draft.align_untimed(song), done)

    def edit_word_times(self):
        """Edit exact seconds with a numbered cue and word reference alongside."""
        self.save_song()
        song = self.song
        if not song.get("ref"):
            raise ValueError("Generate the audio reference first.")
        window = tk.Toplevel(self.root)
        window.title("Review word and phoneme timing")
        window.geometry("900x540")
        window.transient(self.root)
        window.grab_set()
        ttk.Label(window, wraplength=850, text=(
            "Key = cue number. Each entry is [word number, start seconds, end seconds]. "
            "Cue and word numbers start at zero. Optional fourth entry: "
            "reviewed phoneme anchors [[seconds, fraction through the word]]."
        )).pack(fill="x", padx=12, pady=8)
        body = ttk.Panedwindow(window, orient="horizontal")
        body.pack(fill="both", expand=True, padx=12)
        source = tk.Text(body, width=40, wrap="word")
        for i, (start, _, text) in enumerate(self.draft.lyrics(song)):
            numbered = " ".join(f"{j}={word}" for j, word in enumerate(text.split()))
            source.insert("end", f"{i} ({start}s)  {numbered}\n")
        source.configure(state="disabled")
        timings = tk.Text(body, width=52, undo=True)
        timings.insert("1.0", json.dumps(self.draft.word_timings(song), indent=2))
        body.add(source, weight=1)
        body.add(timings, weight=1)

        def save():
            self.draft.save_word_timings(song, json.loads(timings.get("1.0", "end-1c")))
            self.status.set("Reviewed timing saved to draft.")
            window.destroy()

        ttk.Button(window, text="Save timings", command=self.safe(save)).pack(pady=10)

    def sync_lyrics(self):
        """Open the private original-clock workspace and apply reviewed marks explicitly."""
        from .lyric_sync import LyricSync
        from .lyric_sync_server import serve_sync

        self.save_song()
        song = self.song
        session = LyricSync(self.draft, song)
        try:
            url, stop = serve_sync(session)
        except OSError:
            session.close()
            raise
        window = tk.Toplevel(self.root)
        window.title("InvarBeat · Lyrics Sync / סנכרון מילים")
        window.transient(self.root)
        window.grab_set()
        body = ttk.Frame(window, padding=14)
        body.pack(fill="both", expand=True)
        message = tk.StringVar(value="Progress is saved in the browser workspace. / ההתקדמות נשמרת במרחב הסנכרון.")
        if session.source["offset"] is None:
            message.set("Verify the audio pair before applying timings. / יש לאמת את זוג ההקלטות לפני החלת התזמונים.")
        ttk.Label(body, textvariable=message, wraplength=530).pack(fill="x")
        address = tk.StringVar(value=url)
        ttk.Entry(body, textvariable=address, state="readonly").pack(fill="x", pady=8)

        def apply():
            count = session.apply(self.draft, song)
            self.set_lyrics(self.draft.lyrics(song))
            message.set(f"Applied {count} confirmed lines to the draft. / הוחלו {count} שורות מאושרות בטיוטה.")
            self.status.set(message.get())

        def close():
            stop()
            self.close_sync = None
            window.destroy()

        commands = ttk.Frame(body)
        commands.pack(fill="x")
        ttk.Button(commands, text="Open workspace / פתיחת מרחב הסנכרון",
                   command=lambda: webbrowser.open(url)).pack(side="left", padx=2)
        ttk.Button(commands, text="Apply confirmed timings / החלת תזמונים מאושרים",
                   command=self.safe(apply), state="normal" if session.source["offset"] is not None else "disabled").pack(side="left", padx=2)
        ttk.Button(commands, text="Close / סגירה", command=close).pack(side="left", padx=2)
        self.close_sync = close
        window.protocol("WM_DELETE_WINDOW", close)
        webbrowser.open(url)

    def preview(self):
        self.save_song()
        webbrowser.open(self.draft.preview(self.song).resolve().as_uri())
        self.status.set("Opened local audio and lyric preview.")

    def validate(self):
        self.draft.validate()
        self.status.set(f"Valid draft · {len(self.draft.albums)} albums, {len(self.draft.songs)} songs.")

    def publish(self):
        self.draft.validate()
        current = load_json(Path("public/version.json"))["version"]
        major, minor, patch = map(int, current.split("."))
        version = simpledialog.askstring("Publish release", "Release version", initialvalue=f"{major}.{minor}.{patch+1}", parent=self.root)
        if version is None:
            return
        parts = version.split(".")
        if len(parts) != 3 or any(not segment.isascii() or not segment.isdigit() or str(int(segment)) != segment for segment in parts) or tuple(map(int, parts)) <= (major, minor, patch):
            raise ValueError("Enter a higher version in MAJOR.MINOR.PATCH form.")
        note = simpledialog.askstring("Publish release", "Changelog entry", initialvalue="Updated the InvarBeat catalog.", parent=self.root)
        if not note or not note.strip():
            return
        staged = bool(git("diff", "--cached", "--name-only"))
        scope = "\n\nThe release will include all staged Git changes. / הגרסה תכלול את כל השינויים שהוכנו ב־Git." if staged else ""
        if not messagebox.askyesno("Confirm Git publish", f"Build v{version}, commit the saved draft and push to origin/main? This starts the configured Render auto-deploy.{scope}", parent=self.root):
            return
        self.status.set("Building and publishing the confirmed release…")
        self.background(
            lambda: self.draft.publish(version, date.today().isoformat(), note.strip(), include_staged=staged),
            lambda commit: self.status.set(f"Published {commit} to origin/main. Check the Render deployment dashboard."),
        )


def main():
    """Launch from the repository root via the supplied launcher."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--album", help="Open on the first song of this album ID")
    options = parser.parse_args()
    root = tk.Tk()
    try:
        AlbumManager(root, options.album)
    except Exception as exc:
        messagebox.showerror("InvarBeat", str(exc))
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
