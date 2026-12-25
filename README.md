# InvarBeat

<img src="public/icon-192.png" alt="InvarBeat purple waveform" width="80">

Created & Developed by Invar Gervi

**Browser karaoke with local microphone scoring, synchronized Hebrew and English lyrics, and downloadable takes.** InvarBeat uses React, TypeScript, Web Audio and Pitchy. The private catalog contains 23 songs across two albums. The maintainer prepares the timing and pitch data offline. The second album uses the supplied lyrics on 11 playable tracks. One song remains listen-only because its audio alignment did not pass verification.

| Audio engineering guide | What you will find |
| --- | --- |
| [Architecture and data flow](docs/audio/README.md) | From offline catalog preparation to local playback and scoring |
| [Offline DSP](docs/audio/dsp.md) | Waveform comparisons, vocal spectrograms, FFT parameters and guide pitch |
| [Playback, scoring and WAV export](docs/audio/runtime.md) | Clock mapping, microphone calibration and scoring equations |
| [Forced alignment and benchmarks](docs/audio/alignment.md) | Word timing, bidirectional lyrics, measured errors and reproduction commands |
| [Microphone diagnostics](docs/audio/diagnostics.md) | Live readout, controlled tone tests, latency sensitivity and lyric gap recovery |

## Audio architecture

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#000000","primaryColor":"#181022","primaryTextColor":"#fafafa","primaryBorderColor":"#a855f7","lineColor":"#a855f7","clusterBkg":"#100915","clusterBorder":"#6b21a8","edgeLabelBackground":"#181022"}}}%%
flowchart LR
    subgraph Offline["Maintainer computer"]
        Pair["Original + instrumental"] --> DSP["16 kHz alignment, vocal estimate and guide pitch"]
        Cues["Original lyric cues"] --> Align["Forced word alignment"]
        DSP --> Align
        DSP --> Guide["Released pitch JSON"]
        Align --> Words["Released timestamps"]
    end
    subgraph Browser["Player browser"]
        Clock["Instrumental playback clock"] --> Display["Purple lyric sweep"]
        Words --> Display
        Clock --> Frame["Latency-compensated pitch frame"]
        Mic["Microphone → Pitchy"] --> Frame
        Guide --> Frame
        Frame --> Score["Live score and diagnostics"]
        Mic --> WAV["Local WAV export"]
    end
```

## Signal chain evidence

![Three waveforms on the same instrumental clock, with amplitude and time in seconds](docs/audio/assets/waveform-comparison.webp)

**Waveforms · נוסע ברכבי, 2.50–8.20 s.** The aligned original, instrumental and backing-reduced vocal estimate use the same amplitude scale. Each plotted bucket preserves the minimum and maximum over 10 ms. Pair offsets come from FFT cross-correlation on 16 kHz mono PCM.

![Aligned original and vocal estimate spectrograms with frequency in kHz, time in seconds and magnitude in dB](docs/audio/assets/vocal-spectra.webp)

**Spectrograms · the same excerpt.** The display uses a 320-sample Hann window and 5 ms hop. Backing reduction uses a 1,024-sample Hann window and 256-sample hop. Its mask attenuates shared spectral energy while retaining the original phase. See the full [DSP derivation and parameters](docs/audio/dsp.md).

![Published guide pitch with MIDI note on the vertical axis and instrumental time in seconds on the horizontal axis](docs/audio/assets/pitch-curve.webp)

**Guide pitch · the same excerpt.** Praat proposes pitch every 40 ms. Pitchy supplies a second, period-based estimate, and frames without agreement remain unscored. Frequency in Hz maps to MIDI via $m=69+12\log_2(f/440)$.

## Word timing and measured onset error

![English word timing spans in purple against the residual waveform, with time in seconds and legacy and manual onset markers](docs/audio/assets/forced-alignment.webp)

The bilingual aligner compares the aligned original with a backing-reduced estimate. The dashed line marks the legacy cue onset and the dotted line marks the hand-marked acoustic entrance. Accepted word spans drive the sweep from each word's reading edge. In mixed cues, Hebrew and English can fill in opposite directions within the same line.

![Signed synchronization errors in milliseconds by cue, for English and Hebrew, before and after alignment](docs/audio/assets/synchronization-errors.webp)

| Track | Manually marked entrances | Legacy MAE | Aligned MAE |
| --- | ---: | ---: | ---: |
| My Name Is Yoav | 6 | 268 ms | 113 ms |
| נוסע ברכבי | 7 | 429 ms | 123 ms |

The pilot compares first-word onsets against hand-marked spectrogram landmarks using $\mathrm{MAE}=\frac{1}{N}\sum_i|t_i-t_i^*|$. A missing first-word estimate falls back to the legacy cue and retains its error. v1.4.1 recovered **242** additional word spans, raising coverage from **1,127 to 1,369 of 2,038 words** across 11 songs. v1.4.2 reaches **2,038 of 2,038 visually timed words (100%)** by adding **669 dashed-underlined estimates**. The 1,369 existing spans and the measured 113 ms English and 123 ms Hebrew phrase-onset errors are unchanged. The pilot measures 13 phrase entrances. Interior-word timing accuracy remains unmeasured. [Methodology, benchmark data and reproduction](docs/audio/alignment.md)

<details>
<summary>Original onset-review spectrograms</summary>

| English | Hebrew |
| --- | --- |
| ![English hand-marking panels with cue indices and time in seconds](docs/audio/assets/onset-review-en.webp) | ![Hebrew hand-marking panels with cue indices and time in seconds](docs/audio/assets/onset-review-he.webp) |

</details>

## Microphone diagnostics and latency

**Audio diagnostics** shows mic level in dBFS, detected and expected pitch in Hz, confidence, latency in milliseconds, and raw and octave-folded deviation in cents. The white trace follows accepted microphone pitch against the purple guide. The **−48 dBFS RMS** floor rejected the −70 dBFS tone and −50 dBFS hum in controlled tests, with no accepted frames removed in the three source replays.

![Replay scores out of 100 at minus 40, zero and plus 40 milliseconds of analysis-window displacement, with one series per track](docs/audio/assets/latency-sensitivity.webp)

| Track | −40 ms | Centered | +40 ms |
| --- | ---: | ---: | ---: |
| My Name Is Yoav | 71 | 98 | 86 |
| נוסע ברכבי | 73 | 99 | 79 |
| בואי תמי | 24 | 99 | 33 |

Lyrics follow the media clock directly. The scorer selects the guide frame at $i=\lfloor(t_{\mathrm{backing}}-d-1024/F_s)/0.04\rfloor$, where $d$ is calibrated delay in seconds and $F_s$ is the analyser sample rate in Hz. The 1,024-sample term places the observation at the center of its 2,048-sample window. These replays use source-derived vocals and measure score sensitivity to window displacement. They cannot establish physical-device latency or independent singer accuracy. [Diagnostics and replay commands](docs/audio/diagnostics.md) · [Scoring and calibration formulas](docs/audio/runtime.md)

## Install and develop

Use Git, Node.js 24.11 or compatible Node 24 and npm. Clone the private repository and open its root directory. The prepared catalog is committed. Playing, building and deploying require no Python installation.

```sh
npm ci
npm run dev
```

Open the localhost URL printed by Vite. Use localhost or HTTPS for microphone access. A phone visiting a desktop's plain HTTP LAN address may be unable to request permission. On Windows, stop any active preview before running npm ci to release native dependencies. Use a checkout where development tools have write access.

Select a song to preview either mix. The download button saves the selected version under its original filename. Choose Start karaoke, use headphones and enable the mic. Aim the white pitch marker at the purple guide melody. Octaves are interchangeable. If timing feels displaced, adjust the delay in Settings. For automatic measurement, temporarily disconnect headphones and play three pulses through speakers in a quiet room. Recheck after changing audio routes. Re-enable denied permissions through browser site settings.

During karaoke, use the timeline to seek with a mouse or touch. Press the arrow keys on the timeline to move five seconds. **Skip intro** appears for a detected opening gap and leaves a short lead-in before the earliest vocal or lyric cue. To practice a section, open **Practice** on mobile, set **A**, then **B** at least one second later. Clear the loop to continue normally. Seeking and looping save as incomplete, with the score reflecting the latest pass and no personal record. Downloads stay aligned to the original song timeline. Audio diagnostics starts collapsed.

Use **Finish and save** to keep a partially played take and download the portion you recorded. Incomplete scores are stored in history and excluded from personal bests. Audio is available on the immediate results screen. My Records filters and sorts local results. Open a past result to download a card or share again. Web Share sends a PNG and text where supported. Copy text and Song link work separately. A song link opens the selection dialog without transmitting a performance. Clearing browser data removes personal records.

## Verify and preview

```sh
npm test
npm run build
npm run test:ui
npm run preview
```

The Studio browser test also needs the Python audio requirements in the active environment. The UI suite starts the built app and uses Google Chrome with a browser test audio device. If Chrome is unavailable, run `npx playwright install chromium` and set CHROME_CHANNEL to chromium. Preview normally uses http://localhost:4173. Stop the preview with Ctrl+C. Build output in dist includes the static assets and license notices.

See [ARCHITECTURE.md](ARCHITECTURE.md) for contracts, scoring formulas and clock alignment. [PROJECT_STATE.md](PROJECT_STATE.md) records the verification boundaries.

## InvarBeat Studio 1.7

Use [the Studio administration guide](docs/studio.md) for everyday changes. See [all 48 settings, ranges and overrides](docs/studio-settings.md) and [local verification and remaining work](STUDIO_PROGRESS.md). Keep the checkout and backups private.

Install Git, Node 24, Python 3.11–3.13 and Chrome. Run `npm ci` and `python -m venv .venv` from the checkout. On Windows run `.venv\Scripts\python.exe -m pip install -r scripts/requirements.txt` and launch `studio.cmd`. On Linux run `.venv/bin/python -m pip install -r scripts/requirements.txt` and launch `./studio.sh`. With a prepared Python environment use `python -m scripts.studio`. Follow [local model setup](#automatic-lyric-timing) for Hebrew and English word timing.

Studio starts a private loopback editor and a separate site preview. Existing fields autosave to `.cache/studio`. Create an album or choose Singles, import recordings and optional matching lyric text, review the pairing report and preview both mixes. Customize the player under **Site settings**. Validate and run **Test & build** before release. Only the explicitly confirmed publish action can commit and push from clean, synchronized main. Read the [release and recovery procedure](docs/studio.md#validate-and-publish) before using it.

### Studio in pictures

The screenshots show the local editor and its draft preview. [מדריך ניהול בעברית](docs/studio-he.md) · [English administration guide](docs/studio.md)

| Dashboard | Album management |
| --- | --- |
| ![Studio dashboard](docs/images/studio/dashboard.webp) | ![Album management](docs/images/studio/albums.webp) |

| Automatic synchronization | Configuration editor |
| --- | --- |
| ![Audio processing and automatic synchronization](docs/images/studio/synchronization.webp) | ![Site settings and live preview](docs/images/studio/settings.webp) |

| Live preview | Publishing workflow |
| --- | --- |
| ![Draft site preview](docs/images/studio/preview.webp) | ![Validation and publishing](docs/images/studio/publishing.webp) |

## Local Album Manager (legacy)

The manager is a Tk desktop tool in the private checkout. It is excluded from the deployed site. Install Git, Node 24, Python 3.11+ with Tk, and the repository dependencies.

```sh
npm ci
python -m venv .venv
```

- **Windows**. Use the Python installer with Tcl/Tk enabled. Run `.venv\Scripts\python.exe -m pip install -r scripts/requirements.txt`, then double-click `album-manager.cmd` or run it from the repository root.
- **Linux**. Install your distribution's Python Tk and venv packages, such as `python3-tk` and `python3-venv` on Debian or Ubuntu. Run `.venv/bin/python -m pip install -r scripts/requirements.txt`, then `./album-manager.sh`.

1. On **Albums**, enter a title, album artist credit and optional PNG, JPEG, WebP or static SVG cover. Save to the draft. Deleting an album moves its songs to Singles.
2. On **Songs**, enter the song title and track artist credit, choose an album or Single, and import an original and/or instrumental. MP3 is the most portable format. Audio staging preserves the source bytes. Save edits before selecting another item.
3. Import lyrics from text, Markdown, TSV, or existing correction JSON. Save the supplied text, generate a verified pitch reference from both recordings, then choose **Auto-sync full song / סנכרון אוטומטי מלא**. Leave timestamps blank. See [local model setup](#automatic-lyric-timing).
4. **Preview** opens both mixes and timed cues in your browser from local files. **Validate draft** checks media, memberships, alignment and non-overlapping timestamps. A track with no valid reference remains listen-only.
5. On an up-to-date `main`, choose **Publish…**, enter a new version and changelog entry, and confirm. Any companion changes must already be staged in Git, with no unstaged or untracked release files. The confirmation identifies when those changes will be included. The manager builds, creates one release commit, and pushes to `origin/main` using your configured Git credential helper or SSH. The linked Render Static Site deploys on commits to `main` when Auto-Deploy is **On Commit**. [Render automatic deployments](https://render.com/docs/deploys#automatic-deploys)

Drafts and previews are held in `.cache/album-manager`. Push failures leave the local release commit intact. Resolve the Git error and retry `git push origin main` from the terminal. Keep your private repository and original source audio.

### Automatic lyric timing

In the Album Manager environment, run `python -m pip install torch transformers safetensors` in addition to the regular requirements. Keep local snapshots of `radiant-lyrics/sylla-600m-v1` and, for Hebrew or mixed songs, `imvladikon/wav2vec2-xls-r-300m-hebrew`. The manager searches the Hugging Face cache. To select specific snapshot directories set `INVARBEAT_SYLLA_PATH` and `INVARBEAT_HEBREW_CTC_PATH`. The default device is CUDA when available, otherwise CPU. Override with `INVARBEAT_ALIGN_DEVICE`. Inference stays local. Keep model weights and acoustic caches private.

**Auto-sync full song** takes the saved lyric text and the verified recording pair. It asks before replacing existing draft timings, keeps the wording and records estimates separately. Preview the original and instrumental, especially repeated sections and overlapping responses. Speaker names and unmatched parts stay unswept. An inactive line stays in the editor with identical start and end times. Re-run after replacing recordings or changing lyrics. [Method, limitations and listening results](docs/audio/alignment.md#automatic-full-song-alignment)

**סנכרון אוטומטי מלא** פועל מקומית. שמרו את מילות השיר ללא חותמות זמן, הוסיפו את ההקלטה המקורית ואת הפלייבק וצרו קובץ ייחוס מאומת. בחרו בסנכרון האוטומטי ואשרו החלפת תזמונים קיימים בטיוטה במידת הצורך. הנוסח נשמר. שמות הדוברים ומילים שלא זוהו אינם נצבעים. בדקו בתצוגה המקדימה את הפזמונים, קולות הרקע והקטעים האינסטרומנטליים.

### Word timing and review

Open **Lyrics Sync / סנכרון מילים** on a saved song to play the original mix and mark the supplied lyrics. Press **Space** at each line's start. Each stamp closes the preceding open line at that point. Press **E** or use **Mark end** for an exact end, including the final line. Select any row to replay it, seek in the audio player, review a saved proposal, or type corrected times. **Undo** restores the previous mark.

Confirmed windows queue word alignment in the background. Acoustic spans and display estimates are labeled separately. The tool uses the existing local Hebrew CTC checkpoint for Hebrew and local multilingual Whisper for other supported text. It finds cached snapshots or uses `INVARBEAT_HEBREW_CTC_PATH` and `WHISPER_PATH`. Display estimates are available when acoustic alignment is unavailable, including on songs with no verified backing offset.

Progress, undo history, and the saved playhead live under `.cache/album-manager/sync`. Reopen the same song to resume. With a verified pair, choose **Apply confirmed timings** in the Album Manager window after reviewing the lines and words. This converts them once to the backing clock and writes to the local draft. Reapply after word alignment finishes if you applied the line marks first.

A draft song designated `listenOnly` keeps its in-progress lyrics in Album Manager. The published catalog includes its audio and credits and has no karaoke reference or backing offset.

After generating the song reference, use **Align words** in Album Manager. The tool runs the local multilingual Whisper model against the original and a backing-reduced copy. Set `WHISPER_PATH` to the local model directory and optionally set `INVARBEAT_ALIGN_DEVICE=cuda`. Only consistent word timings are exported as alignment anchors. For legacy and manually edited cues, preview and reference generation fill missing word spans from cue boundaries, syllable weights and cached vocal energy. The preview marks estimates with a dashed underline. This step needs no Whisper model.

The older **Align lyrics** action generates sparse Whisper proposals. With a verified pair it stages matching line and word times in the draft and leaves unsupported lines untimed. Otherwise the proposals stay on the original clock. Reports live under `.cache/album-manager/reviews`. For the Hebrew CTC variant configure both `INVARBEAT_HEBREW_WHISPER_PATH` and `INVARBEAT_HEBREW_CTC_PATH` alongside `WHISPER_PATH`. [Earlier pilot](docs/audio/alignment.md#unpublished-hebrew-lyric-pilot)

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
2. Use Node 24.11.0, build command `npm ci && npm run build` and publish directory `dist`. Configure the wildcard rewrite to /index.html. Revalidate HTML, catalog and references. Disable caching on version.json. Use immutable caching for hashed bundles and content-addressed MP3s. Scope microphone permission to self. For a manually configured Render service, confirm the Header Rules for `/`, `/index.html`, `/releases/*/index.html`, `/version.json` and `/sw.js` send `Cache-Control: no-store`. Deploying code to a manually configured service does not itself apply `render.yaml` rules. [Render header rules](https://render.com/docs/static-site-headers)
3. Check the HTTPS site, deep links, version manifest, audio seeking and downloads. Complete a physical microphone take on desktop Chrome, Firefox and Safari and on Android Chrome and iOS Safari. Confirm calibration, background pause, microphone release, rotation, result export and native sharing.
4. For each release increment the numeric version in public/version.json and the npm package files. Set the release date and changelog. Update CHANGELOG.md and PROJECT_STATE.md. Run all checks. Review individual file sizes and git count-objects -vH before committing. This album uses ordinary Git blobs. Never assume LFS pointers become playable audio.
5. Push the approved release to main. Check from an older tab that updates wait until gameplay ends. For rollback, revert the affected commits and release a higher patch number for existing clients.

## License and rights

Copyright 2026 Invar Gervi. Software is licensed under [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and [CONTRIBUTING.md](CONTRIBUTING.md). Recordings, compositions, lyrics, song-specific reference data and artwork are excluded. Third-party runtime notices are assembled in dist/licenses.txt.

For public software distribution export a new clean repository without private history, music, artwork or corrections. Supply authorized replacement art, an empty catalog or cleared examples and adapt album-specific tests. Removing files from the latest commit alone leaves earlier recordings accessible.
