# InvarBeat 1.0.0 — 2026-12-15

Private GitHub release branch main. The production bundle is ready for Render. No hosted deployment or paid service was created.

## Album

- ZIP SHA-256 885E75B0FBE6D057D2B9FDCDCD4AA91DDCBE0675849FAC0B3712A4F94BF34955. The Downloads archive was read without modification.
- All 22 MP3s compared byte-for-byte with the source. Total 63,268,112 bytes, maximum 6,422,087 bytes. No duplicate or unmatched audio.
- My Name Is Yoav was processed first. All 11 songs passed three independent lag checks, including INVAR with TOXIC at +71.5 ms. The catalog contains 495 timed lyric cues and 23,163 nonzero pitch frames.
- Local Whisper turbo and Praat generated draft reference data. Three opening passages have targeted corrections. Human review remains necessary, particularly for Hebrew, harmonies, spoken passages and timing gaps.
- The full preprocessing cache and verified production build are in the local source checkout under the user profile's source/InvarBeat directory. The Documents checkout was synchronized via Git after Windows Controlled Folder Access blocked direct writes. Caches and ZIP files are ignored.

## Verification

A clean npm ci, TypeScript check and Vite production build succeeded on Windows with Node 24.11.0. Vite reported ignored use-client directives in the Lucide dependency. No server rendering is used.

Five Node tests passed for pitch, octave folding, timing, noise, silence, record storage and version ordering. Four Python tests passed for aliases, signal alignment, rejection, pitch and all 11 release references. Four Chrome tests passed for responsive RTL/LTR layouts from 320 to 1440 pixels, playback, downloads, permission denial, a complete accelerated browser test take, controls, PNG export, clipboard, history and delayed update reload.

No physical microphone, speaker calibration, native share sheet, mobile hardware, Safari, Firefox or deployed Render site was tested. See README.md for the release checklist. Keep the album and Git history private until the relevant rights are cleared.

## 1.1.0 update

The compact player uses the verified original-to-instrumental offset to switch versions. Browser coverage includes a 22-second extended intro, paused and playing handovers, volume preservation, and reloadable Hebrew lyric corrections with JSON export.

Only ים השמן was used for new Hebrew transcription trials. The published pilot joins one previously split phrase. Uncertain wording remains draft. All 11 pitch references were reviewed separately with the existing audio, without transcribing the album again.

The replay check used aligned vocal estimates from the supplied tracks with sample windows displaced by 10 ms. Across 11 tracks, matched scores ranged from 67–97 for earlier windows and 83–97 for later windows. A 200 ms delay scored 6–41. Compensating that delay restored the corresponding aligned score. A six-semitone shift, seeded broadband noise and silence scored zero across all tracks. בואי תמי is the least robust reference in this check. Roughly 30% of its previously eligible frames remain, reflecting limited confidence in the guide melody. This evaluates the scoring pipeline on the source recordings and cannot establish accuracy on a physical microphone.

Historical takes remain visible and labeled. New bests and summary statistics use the current scoring version. The original recordings and archive were unchanged.

## 1.3.0 update

Early saves retain a score for the elapsed backing timeline and stay out of full-song personal bests. Both result downloads are trimmed to the saved duration. Recordings remain in browser memory on the immediate results screen.

Album metadata is separate from track attribution. The Local Album Manager stages edits and media in .cache/album-manager. The confirmed publish path validates, builds, commits and pushes to origin/main. Render is configured for On Commit for the linked main branch. The manager and its previews are excluded from the static build.


## 1.5.2 PWA update

Render served 1.5.1 at investigation time. Its live HTML and version responses had an edge TTL of 300 seconds despite the repository's stricter header rules. The new updater checks a release-specific HTML path before navigation. A same-origin test with historical 1.5.0 and 1.5.1 builds and an active worker confirmed that settings and history survive, and that both recordings remain available on the results screen before the update. The next transition to 1.5.2 also passed.

## 1.5.4 lyric direction update

Lyric lines resolve their direction from the original text while each word remains isolated for bidirectional layout and its own highlight sweep. Browser regression coverage checks Hebrew, English and mixed-line positions and timed progression. Lyric alignment data is unchanged.

## 1.5.5 seek sampling update

The post-seek analyser settling gate converts latency and window delay from milliseconds to seconds. Browser tests cover both latency settings, forward and backward seeks, loops, and skipped and repeated recording exports.

## 1.5.6 pitch display update

The live trace shows accepted microphone pitch without reference-dependent octave folding. A fixed padded scale covers the accepted 70–1100 Hz range; scoring remains octave-tolerant. Browser checks cover a constant tone across guide changes and low and high vocal pitches.
