# Changelog

## 1.7.0 — 2026-12-25

- Add local bilingual InvarBeat Studio for catalog editing, automatic processing, previews and reviewed publication.
- Add versioned website settings and song overrides. Preserve the v1.6.1 catalog and default scoring.

## 1.6.1 — 2026-12-23

- Improve automatic lyric synchronization for the new album.

## 1.6.0 — 2026-12-19

- Add a new album with automatically estimated lyric timing.

## 1.5.6 — 2026-12-19

- Show actual live microphone pitch on a fixed vocal-range scale; scoring remains octave-tolerant.

## 1.5.5 — 2026-12-19

- Fixed live pitch feedback and scoring after seeks and practice loops.

## 1.5.4 — 2026-12-19

- Fixed Hebrew karaoke word highlighting order and preserved mixed-language reading order.

## 1.5.3 — 2026-12-17

- Fixed per-word karaoke highlighting direction for Hebrew and English lyrics.

## 1.5.2 — 2026-12-17

- Verify each new release entry page before reloading and defer updates until gameplay and results are closed.
- Keep HTML and version checks network-only. Version the worker's bundle cache and remove obsolete bundle caches without clearing app data.

## 1.5.1 — 2026-12-17

- Kept the app palette under its theme switch and used black for the installed app’s launch chrome.
- Made mobile karaoke more compact, with white dark-theme lyrics and A/B controls behind Practice.

## 1.5.0 — 2026-12-17

- Added keyboard, touch and pointer seeking, Skip Intro and A/B practice loops to karaoke.
- Resynchronized lyrics, pitch feedback and local recording across jumps. Practice takes remain downloadable and are saved as incomplete.
- Unified spacing, headings and touch target sizing while retaining both themes and RTL layouts.

## 1.4.2 — 2026-12-17

- Added clearly marked lyric timing estimates for all 669 words without published spans, reaching visual coverage for all 2,038 catalog words.
- Kept existing lyric text and anchors, and kept both cues visible when word spans overlap during playback.
- Applied the same cached offline estimation to new imports, Album Manager previews and published corrections.

## 1.4.1 — 2026-12-17

- Added optional live audio diagnostics and an octave-aligned microphone trace against the pitch guide.
- Applied a −48 dBFS live RMS floor and recovered 242 additional lyric word spans.
- Embedded measured audio engineering figures, score sensitivity and synchronization results in the project README.

## 1.4.0 — 2026-12-17

- Added playback-synchronized purple word highlighting and offline lyric timing review in Album Manager.

## 1.3.1 — 2026-12-15

- Refined the purple and AMOLED themes, mobile layout and installed app icons.

## 1.3.0 — 2026-12-15

- Save and export unfinished takes without affecting full-song personal bests.
- Organize existing tracks by album and support singles.
- Add a local album and song manager with confirmed Git publishing.

## 1.2.2 — 2026-12-15

- Replaced automatic captions with the supplied original lyrics for all 11 karaoke songs and retimed them to the backing tracks.

## 1.2.1 — 2026-12-15

- Added browser installation support with standalone display and branded app icons. Songs continue to stream on demand.

## 1.2.0 — 2026-12-15

- Download the current karaoke take as vocals-only WAV or a synchronized full mix. Recordings stay in browser memory until you leave the results screen.

## 1.1.0 — 2026-12-15

- Simplified the library, player and karaoke interface.
- Preserve aligned playback position, volume and playback state when switching mixes.
- Improved microphone scoring and added local lyric correction with JSON export.

## 1.0.0 — 2026-12-15

- Introduced the English and Hebrew karaoke studio, light and dark themes and responsive song library.
- Added 11 verified karaoke pairs, local audio preparation, editable timed transcripts and pitch references.
- Added local scoring, microphone calibration, history, result images, sharing and release detection.
- Added static Render configuration, Apache 2.0 software licensing and automated tests.
