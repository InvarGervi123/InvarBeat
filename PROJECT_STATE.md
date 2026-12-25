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

## Unpublished second album import

The archive ינוור ביט שירים.zip (SHA-256 `2b29cceae8615ec424e1c9e9594fc70b39cc81c8c1c947028bf3667baa39d2c2`) supplied 12 original and instrumental pairs. Source MP3 bytes are preserved; no lyrics were supplied or generated. Eleven pairs passed the existing three-window alignment and pitch review and have references. הג'ינגל של מזיק remains listen-only: its third alignment window disagrees with the first two. Pitch estimates and alignment still require listening review. These changes are local and have not been published.

The first three tracks are credited to ים שמאל and the other nine to הלווה בוס (InvarIron). The supplied lyrics are preserved in `corrections/invarbeat-new-lyrics.json` and staged in Album Manager. הג'ינגל של מזיק still needs a verified audio-pair offset. Do not publish until timing and review are complete.

An offline Album Manager alignment pass stages conservative line proposals and word proposals for review. Unmatched lines stay untimed. For הג'ינגל של מזיק, nine three-second windows at 0–24 seconds found a 1,557-sample lag through 21 seconds but zero lag in the last window; a single global offset is not verified. No independent timing-accuracy benchmark has been established for these new recordings.

The Hebrew CTC follow-up saved review reports for all 12 songs in `.cache/album-manager/reviews`. It proposed 119 of 329 lines and 378 of 1,574 lexical word slots on the backing clock. הג'ינגל של מזיק has five line proposals and 13 word proposals on the original clock only. In the older Hebrew control it reached five of seven independent phrase-onset labels with 34 ms mean absolute error. The new album still lacks independent timing labels. The supplied lyric file and its staged text, the source ZIP, and all 24 MP3s were verified unchanged. The reports are private and leave draft and public lyric timings intact. [Pilot methods and results](docs/audio/alignment.md#unpublished-hebrew-lyric-pilot)

An anchor-bounded CTC replay reused the initial reports and cached acoustic posteriors. It raised coverage to 121 lines and 386 word proposals on timed lines. It also recorded 34 partial word proposals on untimed lines and 71 separate display estimates. Existing proposals, the draft and public data were preserved, and the results remain local. [Gap recovery and controls](docs/audio/alignment.md#constrained-gap-recovery)

A separate cache-only whole-song dynamic programming pilot tested two recordings. The joint path generated more estimates on the multi-speaker track, while the estimates corroborated by both audio views had lower coverage than the current method on both recordings. The batch was limited to the pilot and Album Manager continues to use the current method. [Whole-song pilot results](docs/audio/alignment.md#whole-song-dynamic-programming-pilot)

Album Manager now opens Lyrics Sync for manual original-clock cueing and proposal review. Confirmed line windows queue local word alignment, with display estimates stored separately. The browser saves progress and undo history between sessions. Applying confirmed timings is an explicit local draft operation against the verified backing clock. All 12 new-album songs opened with their supplied lyrics and 135 existing proposals visible across the workspaces.

## v1.6.0 release preparation

The SVG cover is staged in the new album draft. The jingle is designated listen-only, and its lyrics can remain in private sync progress. A disposable v1.6.0 rehearsal verified browser cueing and resume, application on the backing clock, catalog validation, a production build, and a single release commit pushed to a local bare Git repository. It preserved all 23 tracks and artist credits. The real release awaits the maintainer’s synchronization review and approval.

## v1.6.0 release

The new album has automatic approximate line and word timings for its 11 playable tracks. The jingle remains listen-only. Timing accuracy has not been independently measured.

## v1.6.1 automatic synchronization

The working tree and local Album Manager draft contain new timings for the 11 playable second-album tracks. The jingle remains listen-only. Supplied lyric strings, audio, offsets, pitch data and original-album references are unchanged. The manager's bilingual full-song action infers timing locally from a verified pair and untimed text. Only explicitly timed words animate on automatic rows.

Across 115 sampled entrances, mean absolute error fell from 2,184.5 to 46.9 ms. Across 32 reviewed instrumental windows the player swept for 0 of 243.33 seconds. The audit also covers English, repeated refrains and overlapping voices. These are development samples with finite marking uncertainty. See [results and reproduction](docs/audio/alignment.md#automatic-full-song-alignment). Released as v1.6.1.

## v1.7.0 Studio · local preparation, 2026-12-25

The local codex/studio-1.7 branch adds a bilingual loopback Studio, a separate read-only preview, versioned static player settings, immutable draft history and a confirmation-gated publication workflow. The catalog, all 23 songs, credits, lyrics, audio and pitch references are unchanged from v1.6.1. No push to the project remote or Render deployment. [Implementation and verification log](STUDIO_PROGRESS.md) · [Owner guide](docs/studio.md) · [Settings](docs/studio-settings.md)
