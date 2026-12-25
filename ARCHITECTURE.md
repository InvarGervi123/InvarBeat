# InvarBeat architecture

[Audio engineering handbook](docs/audio/README.md)

The deployable artifact is a directory of static files. The maintainer builds the catalog offline. The browser downloads only the selected media, measures the player's input, and owns personal history. There is no account, upload, recording service, server score or remote inference.

## Modules and data flow

| Path | Responsibility |
| --- | --- |
| scripts/import_album.py | Convert a trusted release ZIP into audio assets, references and the public catalog. |
| scripts/album_manager.py and scripts/album_manager_data.py | Edit local drafts, reuse the audio pipeline, and publish reviewed changes through Git. |
| public/albums.json and public/catalog.json | Store album metadata separately from track credits. Optional album IDs link songs to releases. |
| src/main.tsx | Own page state, direction, theme, selected song, history and transitions. |
| src/Library.tsx | Search human and alternate names, preview, download and open karaoke for a verified track. |
| src/audio.ts and Settings.tsx | Manage one input stream and the acoustic round-trip measurement. |
| src/Game.tsx | Synchronize audio, pitch canvas, lyric cues and game controls. |
| src/core.ts | Define data contracts, local storage helpers, pitch filtering, grade calculation and version ordering. |
| src/Records.tsx and Results.tsx | Aggregate takes, display individual results and export the same measurements as a graphic or text. |
| src/Updates.tsx | Check release metadata and postpone reloads during a session. |
| src/style.css | Shared color tokens, components, breakpoints, RTL adjustments and motion preferences. |

The navigation state lives in the root component. A direct link uses `/?song=<id>` and opens a detail dialog. Moving to karaoke unmounts the preview. A permission request belongs to one Input instance. Closing its context before the permission prompt resolves also stops any subsequently acquired track. Leaving a take releases the stream and cancels animation callbacks. The backing element's ended event saves a full take. Finish and save stores an incomplete take.

## Studio 1.7

[Owner workflow, limitations and recovery](docs/studio.md) · [Versioned settings](docs/studio-settings.md)

Studio uses Python standard-library HTTP and an unbundled, dependency-free browser UI under `scripts/studio_ui`. This keeps the established offline analysis code callable in-process. Neither the editor nor its endpoints are part of Render or dist. One process holds a workspace lock. Both HTTP listeners bind to 127.0.0.1 with distinct ports and exact Host checks. Admin URLs contain a per-launch random capability. POST requests require the matching Origin. The read-only preview overlays draft data, media, an inert configuration element and edited references on the built static app. It does not register the service worker. Treat local users and the checkout as trusted.

`scripts/studio_data.py` extends CatalogDraft. Atomic head replacement selects a private JSON revision, with 60 previous revision IDs and a redo stack. A digest locks the draft to the baseline catalog, settings and version. Generated references are stored by digest, so undo can return to an earlier recording pair. Original media stays byte-addressed. The UI submits only editable fields and opaque upload IDs. ZIP entries are bounded and flattened to generated paths. Asset and static SVG checks come from the legacy engine. Backups materialize the referenced assets and complete draft state before exposing the snapshot for restoration.

`scripts/studio.py` serializes mutations and checks the last observed revision. A background job saves the remaining song IDs and checkpoints verified guides before calling the unchanged AutomaticLyrics path. Cancellation occurs between songs. Progress events append to a private JSONL log. Pitch gaps describe unvoiced guide frames. They may include uncertain detections. No generated observation enters the production scorer.

`src/site-schema.json` supplies bilingual controls and defaults. Studio validates import and scope, then `scripts/check-site.mjs` independently validates static inputs before building. `src/site.ts` resolves the bundled configuration or the draft preview and computes scoring comparison groups per song. Default scoring remains version 2. The values in the playback section below are defaults. The manifest builder applies installed appearance settings to dist. No secret values or unrestricted markup are configurable.

`scripts/studio_release.py` prepares release inputs and tests a temporary candidate against local Node dependencies. Only the confirmed path checks the remote, saves both backups, applies enumerated files and pushes a normal main commit. It attempts to restore files if a pre-commit operation fails. A failed push retains the local commit. Rollback stages a prior content snapshot and uses a higher release version. The optional Render verifier polls HTTPS release markers without a provider token.

## Import contract

The manifest stores a stable normalized-title digest, title, artist, artwork index, optional original and back descriptors and an optional ref URL. A file descriptor contains the complete source basename for downloads, a content-derived URL and decoded duration in seconds. Renaming a canonical title changes its ID unless a normalization alias preserves the old key. When two recordings collide on a title and role the importer reports ambiguity and separates the extra recording. Use explicit aliases for future albums with colliding titles.

The importer reads ZIP members in memory. It writes only digest-based filenames, skips byte duplicates and never rewrites the ZIP. A name match proposes a pair. For each candidate it downmixes and resamples both signals to 16 kHz, then locates excerpts centered at 18%, 50% and 82% of the backing within the original. FFT cross-correlation efficiently searches all lags. The peak normalized by the two window energies must exceed 0.15 at every location and lag spread must stay below 25 ms. A mismatch leaves a listen-only entry. The method assumes a common backing mix and a fixed time offset. It rejects many alternate edits, tempo changes and unrelated masters.

Each reference stores three [lag in samples, strength] checks and a signed offset in seconds. Original time equals backing time plus offset. The importer crops or pads the original once, so the game must never apply the offset again. INVAR uses TOXIC with +1144 samples (+71.5 ms). Two longer intros measured +186744 and +356343 samples.

Album Manager can use local Hebrew Whisper and XLS-R CTC for untimed Hebrew-heavy imports. The model aligns the supplied lyric words against the original and the backing-reduced signal on the original clock. Agreement gates produce a private review report. The verified pair offset maps proposals to the backing clock. The legacy proposal action stages sparse matches for verified pairs and leaves unsupported lines untimed.

Lyrics Sync runs a private loopback browser player from Album Manager. The original recording is streamed directly from the saved asset. Progress is keyed by recording and exact lyric text, independent of the draft. The word worker aligns confirmed windows and keeps acoustic spans and display estimates separate. Applying a workspace requires a verified audio pair and writes only confirmed cuts and supported word spans to the draft.

To estimate vocals from a full mix, the importer measures relative gain in energetic backing bins and attenuates the corresponding short-time Fourier magnitudes. It preserves phase, then inverts the transform. This is approximate. Reverb, harmonies and arrangement differences can leave residual instruments or remove some singing. Praat autocorrelation selects periodic frames. The pitch array contains integer MIDI every 40 ms with zero for unvoiced samples. A minimum of 25 voiced frames gates game availability. Local Whisper word timings become [start, end, text] cues on the same backing timeline. Manual corrections take precedence. Preview edits are stored per song on the current device. They can be exported in the importer format.

## Playback and scoring

Seeking splits the recording interval and starts a new scoring pass at the destination on the backing clock. The microphone analyser settles before observations enter the fresh pass. The pitch display and lyrics read the destination immediately. The white trace shows actual accepted pitch on a fixed scale covering the microphone detector range; scoring remains octave-tolerant. Export keeps the original song clock, leaves uncaptured regions quiet and uses the latest available voice samples on repeated passages. Any seek or enabled loop marks the take incomplete, including when it reaches the natural end.

The detail dialog keeps two media elements. Both start with preload disabled. Playing one prepares the other. The outgoing mix stays audible while the target loads and seeks. At handover read the outgoing position again, convert it using the song offset, clamp to the destination duration and carry volume, mute and playing state. Media seeking, buffering and browser autoplay policy still affect the handover. Parts of an extended intro have no equivalent in the backing, so those positions map to its beginning.

Praat proposes melody on the instrumental timeline. The preprocessing filter uses Pitchy to check that the pitch class agrees within 75 cents at the frame center and on nearby windows. Disputed frames become unscored. This trades some coverage for confidence and does not remove all contamination from the original mix.

The analyser uses a rolling 2048-sample buffer with no output to speakers. Pitchy rejects weakly periodic samples, and live scoring uses an explicit −48 dBFS RMS floor. The optional diagnostics panel shows the raw and accepted measurements from that same analyser window. The media clock selects a corresponding reference frame after subtracting calibrated speaker-to-mic delay and half the analyser window. Reference timestamps are already aligned to the instrumental. Applying the original mix offset again would shift scoring. Background tabs pause the game. Use headphones to limit pitched backing bleed.

The recent pitch number is mean pitch credit over eligible reference frames in the trailing second. It displays a dash when that window has no scorable melody. The cumulative score grades the elapsed prefix. A missed or unvoiced frame among scorable frames earns zero. The final score uses the same weighting over the complete reference.

| Metric | Weight | Calculation |
| --- | --- | --- |
| Pitch | 60% | Average per-frame credit. Octave-folded error up to 50 cents earns full credit, then decreases linearly to zero at 125 cents. |
| Timing | 30% | Mean per-note attack credit. Take the best pitch match weighted by how early it lands in each consecutive equal-pitch run. The attack weight falls to zero after 200 ms. |
| Duration | 10% | Mean per-note fraction of frames receiving at least half pitch credit. |

Source-matched replay checks exercise real aligned vocal estimates, with analysis windows shifted 10 ms from the reference center. These checks also cover 200 ms late, compensated, six semitones off, broadband noise and silence. They do not reproduce a physical microphone or prove the reference follows the intended singer in every section.

## Lyric timing

**Auto-sync full song / סנכרון אוטומטי מלא** calls `CatalogDraft.auto_sync` for a saved, verified pair. `scripts/auto_lyrics.py` caches model outputs by audio and model identity. `scripts/vocal_alignment.py` searches the original clock using only recordings and ordered lyric text. Conversion to backing seconds subtracts the signed offset once. See [measurement and replay](docs/audio/alignment.md#automatic-full-song-alignment).

For rows listed in `vocalOnly`, only explicit `words` and `estimatedWords` spans sweep. An omitted slot is static. A zero-width cut retains a source row without reserving playback time. An overlapping response can have its own estimated spans even when its cut is empty. The original preview merges `previewWords` for boundaries outside the backing, already expressed in backing seconds and potentially negative. The instrumental uses clipped spans. The manager and browser retain these fields only on exact cue matches. Changing a line restores legacy fallback for that line.

The shipped cue text and line bounds remain the source for fallback display. Optional `words` entries map a zero-based cue number to sparse word timing tuples indexed by whitespace. The browser samples the media element clock directly and subtracts the signed original-mix offset for the vocal preview. Each word resolves its own reading direction and sweeps from that edge. Reviewed intra-word anchors are optional. On legacy cues a separate `estimatedWords` map completes sparse `words` using neighboring anchors, language-dependent syllable weights and a cached 10 ms backing-reduced RMS envelope. The browser identifies these estimates with dashed underlines, preserves overlapping cue tails and falls back to bounded linear interpolation for local lyric edits. Original cue strings and supported anchors remain the authoritative text and timings.

The offline aligner applies the existing instrumental alignment and compares forced Whisper alignment in two views of the same recording. Agreement and decoder confidence gate publication. An isolated acoustic attack can supply the first word boundary when the following boundary is agreed. Whisper timing tokens do not establish phoneme boundaries.

Alignment text is separate from the unchanged displayed lyrics. Recognized speaker labels and explicit instrumental directions are excluded, while sung parentheticals and repeated words retain their original display-word indices. Unrecognized directions still need manual review. Acoustic proposals remain sparse and do not establish timings for missing lines.

The pilot references in `tests/lyrics-onsets.json` are hand-marked phrase entrances from spectrograms of the backing-reduced audio. Mean absolute onset error was measured using the first timed word when available and the existing cue start otherwise. My Name Is Yoav improved from 268 ms to 113 ms across six entrances. נוסע ברכבי improved from 429 ms to 123 ms across seven. These are visual acoustic landmarks with finite marking uncertainty. The sample measures phrase entries, so it cannot establish the error of every word boundary in the album.

## Persistence, sharing and updates

Keys prefixed by ib. in localStorage hold history, language, dark mode, delay and version guards. Each take stores an ISO date, stable song ID, component percentages, total and record-at-the-time indicator. Best scores are derived from the full history. Zero is retained as a real result. When a write fails the UI warns and keeps the take in memory. Clearing site data removes history. Early saves store the elapsed backing position and grade only the compensated prefix. They remain visible in history and are excluded from full-song bests. The requested WAV export ends at that same backing position.

The result canvas renders a 1080 × 750 graphic with bundled fonts. A temporary blob URL enables download. Web Share uses a file where supported and text otherwise. Clipboard failure falls back to manual copy. A link identifies the song, never a private history entry.

The bundle embeds the release version and checks network-only metadata on startup, focus, return to the app and every two minutes. The updater confirms the version marker on a distinct release HTML path before showing a five-second announcement. Detail, gameplay, settings and results defer navigation, preserving in-memory recordings until the player leaves results. The worker activates independently of page navigation and removes only obsolete InvarBeat bundle caches. It caches content-hashed bundles on demand. HTML, metadata, music and local storage stay outside those caches.

