# InvarBeat

<img src="public/icon-192.png" alt="InvarBeat purple waveform" width="80">

Created & Developed by Invar Gervi

**Browser karaoke with local microphone scoring, synchronized Hebrew and English lyrics, and downloadable takes.** InvarBeat uses React, TypeScript, Web Audio and Pitchy. The private catalog contains 11 songs by Yam I Am Unfiltered. The maintainer prepares the timing and pitch data offline.

| Audio engineering guide | What you will find |
| --- | --- |
| [Architecture and data flow](docs/audio/README.md) | From offline catalog preparation to local playback and scoring |
| [Offline DSP](docs/audio/dsp.md) | Waveform comparisons, vocal spectrograms, FFT parameters and guide pitch |
| [Playback, scoring and WAV export](docs/audio/runtime.md) | Clock mapping, microphone calibration and scoring equations |
| [Forced alignment and benchmarks](docs/audio/alignment.md) | Word timing, bidirectional lyrics, measured errors and reproduction commands |

The v1.4.0 pilot reduced mean phrase-onset error from **268 to 113 ms** on the English track and **429 to 123 ms** on the Hebrew track. The [methodology and underlying measurements](docs/audio/alignment.md#lyric-onset-pilot) cover 13 manually marked entrances.

## Install and develop

Use Git, Node.js 24.11 or compatible Node 24 and npm. Clone the private repository and open its root directory. The prepared catalog is committed. Playing, building and deploying require no Python installation.

```sh
npm ci
npm run dev
```

Open the localhost URL printed by Vite. Use localhost or HTTPS for microphone access. A phone visiting a desktop's plain HTTP LAN address may be unable to request permission. On Windows, stop any active preview before running npm ci to release native dependencies. Use a checkout where development tools have write access.

Select a song to preview either mix. The download button saves the selected version under its original filename. Choose Start karaoke, use headphones and enable the mic. Aim the white pitch marker at the purple guide melody. Octaves are interchangeable. If timing feels displaced, adjust the delay in Settings. For automatic measurement, temporarily disconnect headphones and play three pulses through speakers in a quiet room. Recheck after changing audio routes. Re-enable denied permissions through browser site settings.

Use **Finish and save** to keep a partially played take and download the portion you recorded. Incomplete scores are stored in history and excluded from personal bests. Audio is available on the immediate results screen. My Records filters and sorts local results. Open a past result to download a card or share again. Web Share sends a PNG and text where supported. Copy text and Song link work separately. A song link opens the selection dialog without transmitting a performance. Clearing browser data removes personal records.

## Verify and preview

```sh
npm test
npm run build
npm run test:ui
npm run preview
```

The UI suite starts the built app and uses Google Chrome with a browser test audio device. If Chrome is unavailable, run `npx playwright install chromium` and set CHROME_CHANNEL to chromium. Preview normally uses http://localhost:4173. Stop the preview with Ctrl+C. Build output in dist includes the static assets and license notices.

See [ARCHITECTURE.md](ARCHITECTURE.md) for contracts, scoring formulas and clock alignment. [PROJECT_STATE.md](PROJECT_STATE.md) records the verification boundaries.

## Local Album Manager

The manager is a Tk desktop tool in the private checkout. It is excluded from the deployed site. Install Git, Node 24, Python 3.11+ with Tk, and the repository dependencies.

```sh
npm ci
python -m venv .venv
```

- **Windows**. Use the Python installer with Tcl/Tk enabled. Run `.venv\Scripts\python.exe -m pip install -r scripts/requirements.txt`, then double-click `album-manager.cmd` or run it from the repository root.
- **Linux**. Install your distribution's Python Tk and venv packages, such as `python3-tk` and `python3-venv` on Debian or Ubuntu. Run `.venv/bin/python -m pip install -r scripts/requirements.txt`, then `./album-manager.sh`.

1. On **Albums**, enter a title, album artist credit and optional PNG, JPEG or WebP cover. Save to the draft. Deleting an album moves its songs to Singles.
2. On **Songs**, enter the song title and track artist credit, choose an album or Single, and import an original and/or instrumental. MP3 is the most portable format. Audio staging preserves the source bytes. Save edits before selecting another item.
3. Import lyrics from text, Markdown, TSV, or existing correction JSON. Untimed lines get blank timestamps. Enter start seconds, end seconds and lyric text separated by tabs. Use the instrumental clock. Generate pitch and alignment for both audio versions. Generation reuses cached audio analyses where possible and keeps the imported lyrics.
4. **Preview** opens both mixes and timed cues in your browser from local files. **Validate draft** checks media, memberships, alignment and non-overlapping timestamps. A track with no valid reference remains listen-only.
5. On a clean, up-to-date `main`, choose **Publish…**, enter a new version and changelog entry, and confirm. The manager builds, commits, and pushes to `origin/main` using your configured Git credential helper or SSH. The linked Render Static Site deploys on commits to `main` when Auto-Deploy is **On Commit**. [Render automatic deployments](https://render.com/docs/deploys#automatic-deploys)

Drafts and previews are held in `.cache/album-manager`. Push failures leave the local release commit intact. Resolve the Git error and retry `git push origin main` from the terminal. Keep your private repository and original source audio.

### Word timing and review

After generating the song reference, use **Align words** in Album Manager. The tool runs the local multilingual Whisper model against the original and a backing-reduced copy. Set `WHISPER_PATH` to the local model directory and optionally set `INVARBEAT_ALIGN_DEVICE=cuda`. Only consistent word timings are exported. Plain line cues remain available where the model is uncertain.

**Edit word times** shows the original text with zero-based cue and word numbers. Enter `[word, start, end]` on the instrumental clock. For manually verified phonemes, you can append interior anchors such as `[[seconds, fraction]]`. Each fraction is the position through the displayed word from its reading edge. Editing a cue invalidates its word times. Other cues retain their timings.

To stage an alignment for review without the desktop tool, run `python -m scripts.align_words <song-id> --device cpu`. The command writes timing JSON under `.cache`. Use the Album Manager editor to review and publish changes.

## Maintainer song import

Use a trusted full-release ZIP outside public. The importer updates matching song IDs and retains other catalog entries. Use `--album-id` to assign the batch to an existing album. The script leaves originals intact and does not prune older assets. Check public for obsolete media before publishing.

Create and activate a Python 3.13 virtual environment. On Windows use .venv/Scripts/Activate.ps1 in PowerShell. On Linux and macOS use source .venv/bin/activate in your shell. Install the importer dependencies and validate one song first.

```sh
python -m venv .venv
# Activate the environment here.
python -m pip install -r scripts/requirements.txt
python scripts/import_album.py "path/to/album.zip" --first
```

The first transcription may download local Whisper turbo weights. Set WHISPER_PATH to a local CTranslate2 model directory for offline use. The CPU path is the default. Optional --device cuda requires compatible GPU PyTorch, CUDA, cuDNN and CTranslate2. Models and Python packages stay outside the deployed site.

1. Name originals like Artist - Title.mp3 and mark instrumentals with קריוקי or instrumental. Use MP3 for portability. WAV, OGG and FLAC depend on local decoder and target browser support. The importer preserves original case and Hebrew.
2. Add exceptional filenames to normalize() with a regression test. TOXIC maps to INVAR and SUNNY maps to סאני. The order list determines the curated picks. Track indexes set the initial list order.
3. Inspect .cache/sample.json, the exported reference, alignment peaks, pitch coverage and lyric timestamps. Compare first and last cues with the backing. The sample command leaves public/catalog.json intact but can update the first reference. Work on a release branch.
4. Run the full import below. Both file digests and a pipeline version key the analysis cache. The first song is reused. Change the .v1.json suffix in the importer when changing analysis. The ignored .cache directory is local to each checkout.
5. Review duplicate, ambiguous and listen-only warnings. Unmatched and rejected recordings have no ref and cannot start gameplay. Update the release-specific test counts when adding songs.

```sh
python scripts/import_album.py "path/to/album.zip"
python -m unittest discover -s tests
npm test
npm run build
npm run test:ui
```

### Correct lyrics and notes

In the song dialog, open **Edit lyrics**. Use the player to find a line, then enter its start and end on the instrumental clock. Choose **Seek to cue** to preview a timestamp or **Add at playhead** to add a cue. **Save on device** uses the edits in karaoke on this browser. **Export corrections** creates a JSON file named for the song ID. Maintainers can put it in corrections/ and rebuild the catalog to publish the edits.

Find the id in public/catalog.json. Copy the lines array from the song's reference into corrections/ID.json, using that id as the filename. Supply the whole array chronologically. Each tuple uses inclusive start seconds, exclusive end seconds and text measured from the beginning of the instrumental.

```json
{"lines":[[1.2,3.6,"First line"],[4.0,6.2,"Second line"]]}
```

An optional complete pitch array replaces the 40 ms MIDI frames. Use zero for rests. Repeat the full import with the cache present, inspect the diff and commit corrections together with regenerated references. Never apply the intro offset twice. Automatic lyrics and melody estimates need human listening review.

### Review transcription and scoring

For ים השמן, compare the shipped automatic cues with Whisper turbo forced to Hebrew, using the aligned vocal estimate with beam size 5. A second trial used the aligned full mix and VAD with 500 ms minimum silence. Forced Hebrew on the isolated estimate preserved more wording in the comparison. The full mix changed more words and timing. Both runs left an unclear closing phrase. Keep uncertain words for listening review. Only an existing split phrase was joined in the released pilot. Other songs keep their previous lyrics.

Run the recording-based scoring check with `python scripts/check_vocals.py` for the pilot or append `all` for the full catalog. The preprocessing Pitchy filter needs npm dependencies installed. Its results are cached alongside the Praat reference. Update the pitch cache suffix when changing that filter.

## Deploy and release

Static hosting exposes audio URLs to site visitors even when the repository is private. Verify rights before any distribution.

1. Connect the private repository to Render, select Static Site on main and use render.yaml as a Blueprint or copy its settings. No server, paid API, database or secret is needed.
2. Use Node 24.11.0, build command `npm ci && npm run build` and publish directory `dist`. Configure the wildcard rewrite to /index.html. Revalidate HTML, catalog and references. Disable caching on version.json. Use immutable caching for hashed bundles and content-addressed MP3s. Scope microphone permission to self.
3. Check the HTTPS site, deep links, version manifest, audio seeking and downloads. Complete a physical microphone take on desktop Chrome, Firefox and Safari and on Android Chrome and iOS Safari. Confirm calibration, background pause, microphone release, rotation, result export and native sharing.
4. For each release increment the numeric version in public/version.json and the npm package files. Set the release date and changelog. Update CHANGELOG.md and PROJECT_STATE.md. Run all checks. Review individual file sizes and git count-objects -vH before committing. This album uses ordinary Git blobs. Never assume LFS pointers become playable audio.
5. Push the approved release to main. Check from an older tab that updates wait until gameplay ends. For rollback, revert the affected commits and release a higher patch number for existing clients.

## License and rights

Copyright 2026 Invar Gervi. Software is licensed under [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and [CONTRIBUTING.md](CONTRIBUTING.md). Recordings, compositions, lyrics, song-specific reference data and artwork are excluded. Third-party runtime notices are assembled in dist/licenses.txt.

For public software distribution export a new clean repository without private history, music, artwork or corrections. Supply authorized replacement art, an empty catalog or cleared examples and adapt album-specific tests. Removing files from the latest commit alone leaves earlier recordings accessible.
