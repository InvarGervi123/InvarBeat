# InvarBeat architecture

The deployable artifact is a directory of static files. The maintainer builds the catalog offline. The browser downloads only the selected media, measures the player's input, and owns personal history. There is no account, upload, recording service, server score or remote inference.

## Modules and data flow

| Path | Responsibility |
| --- | --- |
| scripts/import_album.py | Convert a trusted release ZIP into audio assets, references and the public catalog. |
| src/main.tsx | Own page state, direction, theme, selected song, history and transitions. |
| src/Library.tsx | Search human and alternate names, preview, download and open karaoke for a verified track. |
| src/audio.ts and Settings.tsx | Manage one input stream and the acoustic round-trip measurement. |
| src/Game.tsx | Synchronize audio, pitch canvas, lyric cues and game controls. |
| src/core.ts | Define data contracts, local storage helpers, pitch filtering, grade calculation and version ordering. |
| src/Records.tsx and Results.tsx | Aggregate takes, display individual results and export the same measurements as a graphic or text. |
| src/Updates.tsx | Check release metadata and postpone reloads during a session. |
| src/style.css | Shared color tokens, components, breakpoints, RTL adjustments and motion preferences. |

The navigation state lives in the root component. A direct link uses `/?song=<id>` and opens a detail dialog. Moving to karaoke unmounts the preview. A permission request belongs to one Input instance. Closing its context before the permission prompt resolves also stops any subsequently acquired track. Leaving a take releases the stream and cancels animation callbacks. Only the backing element's ended event saves a score.

## Import contract

The manifest stores a stable normalized-title digest, title, artist, artwork index, optional original and back descriptors and an optional ref URL. A file descriptor contains the complete source basename for downloads, a content-derived URL and decoded duration in seconds. Renaming a canonical title changes its ID unless a normalization alias preserves the old key. When two recordings collide on a title and role the importer reports ambiguity and separates the extra recording. Use explicit aliases for future albums with colliding titles.

The importer reads ZIP members in memory. It writes only digest-based filenames, skips byte duplicates and never rewrites the ZIP. A name match proposes a pair. For each candidate it downmixes and resamples both signals to 16 kHz, then locates excerpts centered at 18%, 50% and 82% of the backing within the original. FFT cross-correlation efficiently searches all lags. The peak normalized by the two window energies must exceed 0.15 at every location and lag spread must stay below 25 ms. A mismatch leaves a listen-only entry. The method assumes a common backing mix and a fixed time offset. It rejects many alternate edits, tempo changes and unrelated masters.

Each reference stores three [lag in samples, strength] checks and a signed offset in seconds. Original time equals backing time plus offset. The importer crops or pads the original once, so the game must never apply the offset again. INVAR uses TOXIC with +1144 samples (+71.5 ms). Two longer intros measured +186744 and +356343 samples.

To estimate vocals from a full mix, the importer measures relative gain in energetic backing bins and attenuates the corresponding short-time Fourier magnitudes. It preserves phase, then inverts the transform. This is approximate. Reverb, harmonies and arrangement differences can leave residual instruments or remove some singing. Praat autocorrelation selects periodic frames. The pitch array contains integer MIDI every 40 ms with zero for unvoiced samples. A minimum of 25 voiced frames gates game availability. Local Whisper word timings become [start, end, text] cues on the same backing timeline. Manual corrections take precedence.

## Real-time scoring

Pitchy analyzes a rolling 2048-sample time-domain buffer. The microphone graph has no connection to the speakers. A level below −42 dB, clarity below 0.90 or frequency outside 70–1100 Hz yields no observation. MIDI equals 69 + 12 log2(Hz / 440). Doubling frequency adds 12, which makes octave folding a modulo operation.

The media element supplies elapsed seconds. Animation frames only schedule work. The input index is floor((elapsed − latencyMs / 1000) / 0.04). The player hears an output event before their input reaches the analyser. Subtracting the estimated round trip associates delayed observations with the earlier reference. Calibration takes the median of three measured pulses when the spread is at most 60 ms. Headsets require manual adjustment. The default 80 ms is a starting estimate. Neither calibration nor score processing can distinguish a singer from all other pitched sound. Wear headphones while playing.

A note is a consecutive run of identical nonzero MIDI frames. Rest frames contribute nothing. The first observed periodic sample per processed frame is stored. Skipped reference frames count as misses. For the live display the algorithm grades only the elapsed prefix. Final grading includes the full reference.

| Metric | Weight | Calculation |
| --- | --- | --- |
| Pitch | 60% | Average voiced-reference frame credit. Nearest octave distance up to 0.25 semitones earns full credit. Credit falls linearly to zero at 2 semitones. Missing frames earn zero. |
| Timing | 30% | Mean note attack credit. The first periodic observation at note onset earns 1, decreasing by 0.2 per frame to zero at 200 ms. No attack earns zero. |
| Duration | 10% | Mean across notes of voiced observations divided by expected frames. |

Each component is rounded to a percentage, then the weighted sum is rounded. A sustained off-key tone can earn rhythm credit. This is a local practice score, without lyric recognition or anti-cheat guarantees. No random score or browser test fixture is present in the production runtime.

## Persistence, sharing and updates

Keys prefixed by ib. in localStorage hold history, language, dark mode, delay and version guards. Each take stores an ISO date, stable song ID, component percentages, total and record-at-the-time indicator. Best scores are derived from the full history. Zero is retained as a real result. When a write fails the UI warns and keeps the take in memory. Clearing site data removes history.

The result canvas renders a 1080 × 750 graphic with bundled fonts. A temporary blob URL enables download. Web Share uses a file where supported and text otherwise. Clipboard failure falls back to manual copy. A link identifies the song, never a private history entry.

The bundle embeds the release version. The app requests the deployed manifest on startup, focus and every two minutes with a unique query and no-store. Only higher numeric triples qualify. Detail, gameplay and results defer the five-second notification and reload. A stored guard prevents repeated reload loops. If storage is blocked a manual refresh can be necessary.

