# Forced alignment and measured synchronization

[Audio engineering](README.md) · [Offline processing](dsp.md) · [Playback and scoring](runtime.md)

## Automatic full-song alignment

For a new import, follow [Album Manager setup](../../README.md#automatic-lyric-timing). The automatic action needs the two recordings, a verified signed offset and the supplied text in performance order. It ignores all previous timestamps. The player uses static JSON and the media clock. It needs no models.

### Why the earlier methods failed

The original pipeline recovered from the private workspace used a timed transcript, sequence matching and manually corrected passages. Later word alignment worked inside existing cue windows. This history matters when comparing `fffea82`, `999373e`, `5d80086` and `9786112` with the second album. The new material lacked comparable seed times. Recognition sometimes missed whole turns or chose another occurrence of a repeated phrase. Even the recovered method placed the short repeated finale of `250b` over several performances.

In `37a9cca`, missing lines occupied the entire interval between accepted anchors, including the start and end of the file. Subsequent estimation and browser interpolation painted every whitespace slot. For example, the first line of `e3c5` began at zero and ran through a long instrumental introduction. The first voice enters near 27.94 s. The abandoned retry for `437c` placed seven lines before the first voice near 19.25 s. More word refinement inside these windows cannot repair that displacement.

The cached Hebrew speech model had narrow peaks and weak singing coverage. Strict agreement between original and reduced views discarded usable evidence. In the singing pilot many Hebrew sounds had their strongest output in Latin or Arabic letters. Keeping just the Hebrew character scores lost those matches.

### Alignment and playback

1. [Extract local evidence](../../scripts/auto_lyrics.py) from both the mix and the backing-reduced recording on the original clock. Use the untouched mix at uncovered edges. Cache 50 Hz model outputs independently of the lyrics.
2. [Score the supplied characters](../../scripts/vocal_alignment.py) using multilingual singing probabilities, soft cross-script alternatives for Hebrew and a capped Hebrew speech bonus. Require vocal evidence and residual level. Keep display indices intact through matching, including punctuation, names and parenthetical replies.
3. Search the full song in order. A sound can earn evidence only once on the main path. Waiting between phrases across a rest is free. Long holes block in-word transitions. Unsupported turns can be skipped. Refine attacks and releases against the reduced signal. A repeated final syllable may use the first separate burst as an estimate.
4. A closely matching named response can double a lead suffix. For a skipped part of a repeated chorus, three preceding lines must establish a consistent shift before a second local acoustic search can place simultaneous words. These placements are estimates. No singer identification is performed.
5. Map to the backing clock once, clip at its edges and keep original-only preview spans. Carry `vocalOnly` through drafts, corrections, preview and playback. Missing slots on these rows receive no sweep. A row without a main-path interval keeps a zero-width cut in the editor. Only explicit spans can activate it.

### Recorded-audio audit

The initial pilot used `250b` (short turns), `e3c5` (long breaks and repetitions), `ed46` (slow singing), `437c` (speaker changes) and `3fdf` (parenthetical responses) plus two original-album controls. The remaining six playable tracks were processed after the pilot. A further English test on INVAR exposed overlapping chorus lines. Only the second album's 11 playable references were updated.

| Sample | Count | v1.6.0 | Automatic |
| --- | ---: | ---: | ---: |
| New album, mean absolute displayed entrance error | 115 | 2,184.5 ms | 46.9 ms |
| New album, 90th percentile absolute entrance error | 115 | 6,723 ms | 126 ms |
| New album, entrances within 200 ms | 115 | 49 | 109 |
| New album, mean absolute individual word start error | 45 | 2,544.4 ms | 30.9 ms |
| New album, time sweeping in 243.33 s of reviewed instrumental audio | 32 windows | 200.07 s | 0 s |
| My Name Is Yoav, mean absolute entrance error | 6 | 113.3 ms | 11.2 ms |
| נוסע ברכבי, mean absolute entrance error | 7 | 122.9 ms | 16.3 ms |
| INVAR, mean absolute entrance error | 12 | 916.7 ms | 48.7 ms |
| INVAR, mean absolute word start error | 6 | 412.8 ms | 10.5 ms |

[New album landmarks](../../tests/lyric-audit.json) and [additional English landmarks](../../tests/lyric-english-audit.json) come from listening and inspecting the backing-reduced signal. The existing [pilot landmarks](../../tests/lyrics-onsets.json) are a separate control. All times are backing seconds. Keys are zero-based row and optional whitespace slot. The benchmark measures the first displayed sweep, including any early speaker label, and separately the first lexical word (2,098.1 ms to 46.9 ms on the new album). Missing marked predictions fail evaluation. Rest leakage counts the union of swept intervals across singers. The INVAR check also had zero leakage across six windows totaling 20 s in both versions.

These samples were used during development. Four initial landmarks were revised on listening to shorter cuts to disambiguate adjacent syllables. No review landmarks enter inference. The samples have finite onset uncertainty and are not a blind test of unseen songs. Worst sampled new-album errors were 325 ms for an entrance and 257 ms for a word. No claim is made about every word ending. Accompaniment leakage, unmatched ad-libs, very quiet voices, and simultaneous singers with different words can still cause errors.

On the backing clock 318 of 319 rows have timed vocals, with 1,360 stronger word matches and 121 estimates. The unsung countdown in `437c` remains editable. Some supplied words are absent from the recorded performance or lack enough support. Ten slots in `dcf0` are outside the usable backing interval and retained for original preview. A separate run from blank timestamps and empty model-output caches on `250b` reproduced the saved timings exactly.

### Reproduce the comparison

Use the private repository with v1.6.0 history. The tested local snapshots were Sylla `0a228acf0c1351ad0e2734604ee921d497d861e8` and Hebrew XLS-R `b2e683004903f1b11bee2c6092a7c323ed858d82`. The evaluation used PyTorch 2.13.0+cu126 and Transformers 5.15.0. From PowerShell, generate private candidates and score them against the same baseline.

```powershell
$ids = (Get-Content -Raw public/catalog.json | ConvertFrom-Json) |
    Where-Object { $_.albumId -eq 'invarbeat-songs' -and $_.ref } |
    Select-Object -ExpandProperty id
$ids += '871b19eb9f0c', 'f7977cf48f93', 'cac729832e48'
python -m scripts.auto_lyrics @ids
python -m scripts.benchmark_auto --refs .cache/auto-lyrics
python -m scripts.benchmark_auto --refs .cache/auto-lyrics --controls
python -m scripts.benchmark_auto --refs .cache/auto-lyrics --english
```

Run `python -m scripts.benchmark_auto` alone to score the current new-album references without loading a model. The sections below document the earlier pipeline and experiments.

## Align the supplied words

[The offline aligner](../../scripts/align_words.py) receives the released cues and the verified original/instrumental offset. It runs multilingual Whisper through faster-whisper and CTranslate2 against two views of the same material on the backing clock.

| Stage | Implementation |
| --- | --- |
| Analysis views | Backing-reduced estimate and time-aligned original. Each receives a bounded window around the existing line. |
| Model features | The pilot used multilingual Whisper large-v3-turbo with **16 kHz** audio, **128 mel bins**, **400-sample FFT** and **160-sample hop**. |
| Window margins | Reduced view uses **650 ms** on each side. The original uses **950 ms** before and **800 ms** after. Windows are clamped to the audio. Lines longer than **26 s** and token sequences over **350 tokens** are skipped. |
| Forced alignment | Encode the supplied whitespace-delimited words into model tokens. Surround the sequence with edge markers and call the CTranslate2 alignment routine. Map monotonic attention alignment frames to token boundaries. The median-filter width is **7** and the alignment grid is **50 Hz**. |
| Agreement | Both views need mean token probability **≥0.18** for the word. Onsets must agree within **180 ms**, ends within **280 ms**. Accepted estimates are averaged, rounded to centiseconds and checked against the cue window and adjacent words. |
| Boundary guard | Reject spans under **55 ms**, starts more than **420 ms** before the legacy cue, ends more than **600 ms** after it, and candidates overlapping the preceding accepted word. |

An isolated attack in the reduced vocal can replace the first boundary when the second word has an agreed start. This detector compares **10 ms RMS** frames to the larger of **0.001**, **3.5×** the local 25th percentile and **0.20×** the 90th percentile. It searches **−340 to +820 ms** around the old start for a quiet-to-sustained transition. The accepted attack must precede the agreed second word by **65 ms to 2.3 s**. This addresses a failure mode where monotonic alignment sticks the first token to a window edge.

![Released English word spans against a vocal waveform with legacy and manual onset markers](assets/forced-alignment.webp)

The English example is cue **1** of My Name Is Yoav. The rectangles show released word spans. The dashed marker shows the previous line start and the dotted marker shows the independently hand-marked entrance. The plot displays exported spans. It does not visualize internal model attention.

## Hebrew, English and mixed cues

The aligner uses the Hebrew prompt when the line has more characters in the Hebrew Unicode block than ASCII Latin letters. Other lines use the English prompt. Both use the same multilingual tokenizer and the original word sequence, including code-switched words. The heuristic chooses a cue-level prompt. It does not identify language or phonemes per word.

The app keeps the original cue text, punctuation and spacing. Each timed word uses browser bidirectional isolation, so Hebrew fills from the right and English from the left, including inside mixed lines. A sparse timing row has the form `[wordIndex, startSeconds, endSeconds]`. It can optionally carry manually verified interior anchors `[[seconds, fraction], ...]`. The display interpolates across a word between known endpoints or reviewed anchors. Since v1.4.2, gaps receive dashed-underlined display estimates. The release contains word boundaries only, since the model output did not establish reliable phoneme landmarks.

Preferred input for review is a timed line cue on the instrumental clock. Album Manager can run the aligner locally, edit individual boundaries, and accept reviewed phoneme anchors. Changes to a cue's wording or time invalidate the old word timings for that cue.

## Lyric onset pilot

Two tracks were measured before applying the method to all 11 songs. The labels in [the benchmark fixture](../../tests/lyrics-onsets.json) were marked by hand from spectrograms of the backing-reduced recordings. They identify **phrase entrances** at visible acoustic landmarks, with uncertainty from noise, overlapping syllables and the marking resolution. The retained evidence views are:

| English · My Name Is Yoav | Hebrew · נוסע ברכבי |
| --- | --- |
| ![Original English onset-review panels with cue indices and time axes](assets/onset-review-en.webp) | ![Original Hebrew onset-review panels with cue indices and time axes](assets/onset-review-he.webp) |

The panels use a **320-sample Hann STFT**, **240-sample overlap**, **5 ms hop** and an upper display limit of **6.5 kHz**. Panel labels are zero-based cue indices. The English review image includes two extra inspected windows outside the six benchmark labels.

For each manually marked onset $t^*$, the legacy prediction is the shipped line start. The revised prediction is the first word's start when it survives the gates, otherwise the legacy line start. The original benchmark treated rejected first words as the legacy cue start. The metric is $\mathrm{MAE}=\frac{1}{N}\sum_i |t_i-t_i^*|$.

| Song | Marked entrances | Legacy MAE | Released MAE |
| --- | ---: | ---: | ---: |
| My Name Is Yoav | 6 | 268 ms | 113 ms |
| נוסע ברכבי | 7 | 429 ms | 123 ms |

![Signed onset errors before and after for each measured cue](assets/synchronization-errors.webp)

Negative error means the display starts before the hand-marked acoustic entrance. Hollow purple circles show fallback to legacy timing. Both songs passed the benchmark threshold of a **25% MAE reduction**. The v1.4.0 release contained **1,127 timed words out of 2,038 whitespace tokens**. A later pass recovered 242 additional word spans. [Gap recovery](diagnostics.md#recovering-missing-words) The pilot measures a small set of entrances on two tracks. It provides no album-wide word or phoneme error estimate, and accompanying instruments or layered voices can bias both audio views.

## Visual coverage in v1.4.2

| Catalog measure | v1.4.1 | v1.4.2 |
| --- | ---: | ---: |
| Existing alignment anchors | 1,369 | 1,369 |
| Display-only word estimates | 0 | 669 |
| Words with a display span | 1,369 / 2,038 (67.2%) | 2,038 / 2,038 (100%) |

For each missing run, choose the preceding word's end and the following word's start as bounds. Use the line start or end when there is no anchor on that side. The share of the interval assigned to each word starts from a syllable heuristic. English uses vowel groups with a silent-e adjustment. Hebrew uses vowel marks when available and letter count otherwise. Mixed cues are handled token by token.

Internal boundary fractions are mapped through the inverse of $F(t)=0.65U(t)+0.35E(t)$, where $U(t)$ is normalized elapsed time and $E(t)$ is cumulative capped RMS mass within the gap. RMS uses 10 ms frames of the 16 kHz backing-reduced signal, capped at the gap's 90th percentile. Quiet gaps use the duration prior alone. The envelope is cached by the two recording hashes and the signed offset in samples. In packed gaps the algorithm can borrow up to 180 ms from the end of a preceding anchor or the start of a following anchor, bounded by 45% of that word's duration. Three catalog estimates overlap existing spans under this rule. The renderer can also show concurrent cues when their word spans overlap.

The dash-marked estimates have no per-word or phoneme accuracy claim. Bleed, unpointed Hebrew and unreliable line boundaries can all affect them. Comparing the released display's first word with the same 13 hand-marked entrances still yields 113 ms MAE for English and 123 ms for Hebrew. These marks measure phrase starts on two songs. No independently labeled estimate set exists for the 669 added interior and edge spans.

Recreate the catalog display timings with `python -m scripts.align_words --visual-only all` and check coverage and the pilot with the test command below. This uses existing cues and anchors and never runs Whisper. A new import and Album Manager publication use the same estimation code.

## Scoring replay

The [archived v1.1.0 replay](data/scoring-replay-v1.1.0.json) records **scores out of 100** for all 11 songs. It evaluates source-derived backing-reduced audio against the released guide pitch, using alternate analysis windows shifted by **±10 ms**. A controlled **200 ms** delay moves observations five reference frames later. A second run compensates the same delay.

| Condition | Range across the catalog |
| --- | ---: |
| Earlier analysis window, −10 ms | 67–93 |
| Later analysis window, +10 ms | 83–97 |
| Uncompensated 200 ms delay | 6–41 |
| Same delay with compensation | 83–97 |
| Six-semitone offset, seeded broadband noise, silence | 0 for each condition |

The compensated score matched the later-window score for every song in this replay. The same audio sources helped construct the guide, so this test measures controlled sensitivity and time mapping. It cannot establish accuracy for independent singers, device latency or recording quality.

## Reproduce the evidence

From the private repository root, install the Python dependencies in [the maintainer setup](../../README.md#local-album-manager). Figure rendering also requires Matplotlib and Pillow.

```sh
python -m pip install matplotlib pillow
python docs/audio/render_figures.py
python -m unittest discover -s tests -p "test_word_timing.py"
```

Figure rendering decodes two existing track pairs and reads the released JSON. If the original marking PNGs are present in `.cache`, the renderer converts them to compact WebP. With an empty cache, it reconstructs the same spectrogram windows from the audio. The benchmark test uses committed manual labels and exported timestamps.

To audit the archived scoring replay, install the Node dependencies with `npm ci` and run `python scripts/check_vocals.py all` from the repository root. To rerun offline forced alignment for one song, set `WHISPER_PATH` to the compatible local model and run `python -m scripts.align_words 871b19eb9f0c --device cpu`. For the original pilot configuration, use `--device cuda` with the same converted large-v3-turbo model. A rerun stages draft timings in `.cache`, and different model builds or hardware may yield different candidates.

## Unpublished Hebrew lyric pilot

The previous pass proposed 10 of 329 lines. It rejected 299 at exact transcript matching, 17 at forced alignment confidence or boundary checks, and 3 at overlap or range checks. Free recognition on the full mix, a minimum of two matching words, and monotonic exact matching make the first gate sensitive to short lines, spelling differences and repeated lyrics. In the older Hebrew control, Hebrew-tuned Whisper found more passages, but its word timestamps often preceded the hand-marked entrances.

The pilot ran multilingual Whisper large-v3-turbo, Hebrew-tuned Whisper, and Hebrew XLS-R CTC locally. It compared the full mix, the existing backing-reduced signal and Demucs htdemucs vocal stems. The CTC aligner searched both full-track and ASR-bounded regions, using supplied graphemes. The selected review pipeline requires line boundary agreement across the full mix and backing-reduced audio, enough matching words near the CTC path, and plausible boundaries. Individual word proposals have additional acoustic and agreement checks. The report keeps its original-clock evidence and converts compatible proposals to the backing clock using the verified offset. Lyrics, including speaker tags and punctuation, are preserved verbatim in the report. Speaker tags do not receive invented acoustic spans.

| Hebrew control, נוסע ברכבי | Labeled entrances measured | Onset MAE |
| --- | ---: | ---: |
| Previous untimed pipeline | 1 of 7 | 918 ms |
| Multilingual Whisper on full mix | 3 of 7 | 458 ms |
| Hebrew Whisper on backing-reduced audio | 7 of 7 | 458 ms |
| Hebrew Whisper on Demucs vocals | 6 of 7 | 390 ms |
| CTC consensus with mix and backing-reduced audio | 5 of 7 | 34 ms |
| CTC consensus with mix and Demucs vocals | 3 of 7 | 39 ms |

These rows have different coverage. MAE is calculated only on emitted proposals with independently marked onsets. The two misses from the selected configuration are excluded from its MAE and counted in its coverage. On the single shared marker with the previous pipeline, the absolute error improved from 918 ms to 32 ms. In the English control, the previous untimed pipeline reached one of six labels with 1,052 ms error. Multilingual Whisper on the backing-reduced track reached all six with 757 ms MAE. The Hebrew CTC path is enabled only for Hebrew-heavy tracks.

| New-album pilot track | Previous line proposals | CTC line proposals | CTC word proposals |
| --- | ---: | ---: | ---: |
| אמילי גרסא מקוצרת | 1 | 10 of 16 | 40 |
| ארס מזרחי | 0 | 22 of 40 | 60 |
| ניגוב המאדאפאקינג זהב | 0 | 27 of 46 | 87 |
| שיר למורה | 0 | 2 of 12 | 10 |

Across all 12 songs, the selected method produced 119 of 329 backing-clock line proposals and 378 of 1,574 lexical word proposals. Five lines and 13 words for הג'ינגל של מזיק have original-clock proposals because its pair offset remains unverified. The batch saved separate `.ctc.json` review reports and kept existing draft timings.

The new recordings have no independent labels in the pilot. The proposal counts measure coverage. Accuracy for those recordings, word ends, and interior words needs listening annotations. Demucs helped some recognition runs, while the backing-reduced input gave wider CTC consensus coverage in this pilot. MMS forced alignment is another candidate for mixed-language speech with romanized text. Hebrew phoneme alignment with a pronunciation model such as Phonikud and a phoneme acoustic model is a separate experiment. Unpointed Hebrew, code-switches and pronunciation variants require reviewed phoneme targets before phoneme timings can be evaluated. [MMS forced alignment](https://docs.pytorch.org/audio/2.6.0/tutorials/forced_alignment_for_multilingual_data_tutorial.html) · [Phonikud](https://arxiv.org/abs/2506.12311) · [Phoneme acoustic model](https://huggingface.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft)

Use local directories for [multilingual Whisper](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo), [ivrit.ai turbo CT2](https://huggingface.co/ivrit-ai/whisper-large-v3-turbo-ct2) at revision `72ad623`, and [Hebrew XLS-R](https://huggingface.co/imvladikon/wav2vec2-xls-r-300m-hebrew) at revision `b2e6830`. Keep models outside the Git tree. With `WHISPER_PATH` and `HF_HUB_OFFLINE=1` set, run from the repository root:

```sh
python -m scripts.benchmark_lyrics --device cuda --hebrew-whisper PATH_TO_IVRIT_MODEL --hebrew-ctc PATH_TO_XLSR_MODEL f7977cf48f93 871b19eb9f0c be7bf4595dc24474 f1735488118d4b1d e3c59732c04346a3 250beede40a94493
```

For Demucs comparisons, add `--stems DIRECTORY` with htdemucs vocals downmixed to mono and resampled to 16 kHz as `<song-id>.npy` arrays on the original recording clock. The pilot used shift-free inference for reproducibility. The command writes private results under `.cache`. Use `--references` to supply independently marked backing-clock phrase onsets as `{songId: {zeroBasedLineIndex: seconds}}`. [Demucs](https://github.com/facebookresearch/demucs)

### Constrained gap recovery

The second pass fits the supplied graphemes between two timed line anchors or in a gap bounded by line or word times. Exact ASR matches are used in the initial pass and are unnecessary for gap recovery. A gap of up to 24 seconds can be fitted as a sequence. Local retries fit individual phrases between the same anchors, up to 45 seconds, so a missing or incompatible phrase does not force the whole sequence out of place. The two audio views must favor the same placement and beat other onset locations by a combined CTC log-score margin of at least 4.6 nats. Word proposals additionally require acoustic support and grapheme boundary agreement. Competing placements and unsupported boundaries stay untimed.

The album gained 2 line proposals and 8 acoustic word proposals, reaching 121 of 329 lines and 386 word proposals on timed lines. The report also contains 34 acoustic word proposals across 14 still-untimed lines in `partialWords` and 71 bounded display estimates in `estimatedWords`. `recoveredWords` identifies the newly supported subset of `words`. Estimates fill small gaps between word anchors using syllable weights. They have no measured word-boundary accuracy. Of the 208 lines still lacking backing-clock timings, 84 had ambiguous placement, 64 lacked reliable neighboring anchors, 25 failed boundary checks, 15 had weak acoustic support, 10 had an unverified pair offset, 7 exceeded the supported window, and 3 had unsupported characters.

On the older Hebrew control, one of six bounded held-out onsets was recovered. Its timestamp differed from the independent mark by 2 ms. The same onset was the only recovery in four widened windows. None of the 42 wrong-phrase substitutions in the ordinary windows or 20 in the widened windows produced a line proposal. This small control gives no album-wide onset accuracy estimate and does not verify interior word times.

Run `python -m scripts.benchmark_gaps PATH_TO_XLSR_MODEL --device cuda --album` to repeat the control and replay the private album's saved `.ctc.json` reports. It reads cached acoustic posteriors when available, performs no ASR in the replay, and writes separate `.ctc-gaps.json` reports.

### Whole-song dynamic programming pilot

The pilot searches across the entire recording and supplied lyric sequence jointly. CTC grapheme states model each vocal turn. Boundary states absorb unmatched audio, and deletion edges allow absent or unsupported turns to be skipped. Chronological order prevents repeated phrases from reusing frames. Explicit speaker labels create separate turns in the original text order. The model does not identify speakers or separate simultaneous voices. Residual energy supplies a soft activity prior. Existing acoustically supported onsets are soft priors and the control's manual markers are held out. Hebrew grapheme alternatives use final-letter forms and penalized consonant equivalences. [Modern Hebrew consonant mergers](https://www.jewishlanguages.org/hebrew)

| Recording | Current backing-clock proposals | Global path estimates | Global estimates corroborated across the audio views |
| --- | ---: | ---: | ---: |
| נוסע ברכבי | 5 of 8 | 5 of 8 | 2 of 8 |
| שיר למורה | 2 of 12 | 8 of 12 | 1 of 12 |

On the sung control, the current and raw global methods each covered five of seven manual onsets at 34 ms mean absolute error. Across the four shared markers, the current path averaged 34 ms and the raw global path averaged 27 ms. The two corroborated global placements averaged 42 ms versus 37 ms for the current method at those same markers. The multi-speaker song has no independently marked timestamps. Its one corroborated estimate is a new candidate, and removing its two soft anchors preserved the raw placements in this run.

`python -m scripts.benchmark_global PATH_TO_XLSR_MODEL` reads four cached frame arrays and writes `.cache/lyrics-global-pilot.json`. The report keeps independent reference markers separate from acoustic estimates. The pilot was limited to the two recordings above. At the time of that pilot Album Manager used the existing gap-recovery path.
