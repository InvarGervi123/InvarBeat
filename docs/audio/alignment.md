# Forced alignment and measured synchronization

[Audio engineering](README.md) · [Offline processing](dsp.md) · [Playback and scoring](runtime.md)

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
