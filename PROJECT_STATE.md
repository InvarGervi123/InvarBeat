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
