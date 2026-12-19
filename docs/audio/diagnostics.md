# Karaoke synchronization and microphone diagnostics

[Audio engineering](README.md) · [Playback and scoring](runtime.md) · [Alignment benchmark](alignment.md)

## Findings

The live detector previously passed Pitchy's `minVolumeDecibels = -42` through directly. In Pitchy 4.1.0 this becomes an RMS floor of $10^{-42/10}$, equivalent to **−84 dBFS** on an amplitude scale. A clean **−70 dBFS** 440 Hz tone and a **−50 dBFS** 120 Hz hum could pass pitch scoring. The live path now applies an explicit **−48 dBFS RMS** floor. It preserves the rejected candidate frequency and confidence for diagnosis. The offline guide builder keeps its original detector.

| Controlled input | Previous detector | Live detector |
| --- | --- | --- |
| 440 Hz, −70 dBFS | Accepted | Below level floor |
| 440 Hz, −45 dBFS | Accepted | Accepted |
| 120 Hz hum, about −50 dBFS with a −62 dBFS noise bed | Accepted | Below level floor |
| Seeded broadband noise at −60, −45, −30 and −16 dBFS | 0 of 400 accepted | 0 of 400 accepted |
| 110 Hz fundamental with a second harmonic 12× stronger | Estimated 220 Hz | Estimated 220 Hz |

The floor can also reject quiet singing. A louder periodic interferer or pitched backing bleed can still pass, and a strong harmonic can move the estimate by an octave. The synthetic 70 Hz boundary was phase-sensitive near the hard cutoff. Headphones and a fresh latency calibration after an audio-route change help isolate these effects during device testing.

## Diagnostics during a take

Open **Audio diagnostics** in karaoke. The panel shows RMS dBFS, raw pitch in Hz, expected Hz for the actual scored frame, Pitchy clarity, configured latency, scoring offset including half the analyser window, and both signed raw and octave-folded deviation. The white trace plots accepted observations against the purple reference. The trace shows the detected pitch without octave folding; scoring remains octave-tolerant.

The note, clarity and level come from the same analyser window as scoring. The expected frequency uses the same latency-compensated frame, so a disagreement with playback may indicate a timing, guide or capture issue. No reference indication means that frame is unscored.

## Tolerance and clock sensitivity

Scoring retains the existing octave fold and tolerance. A centered note scores 100 in a constant-note fixture at **0, 50 or 1,200 cents**. The same fixture scores **70 at 75 cents**, **30 at 100 cents** and **0 at 125 cents**. These are total scores using the existing pitch, attack and sustain weights. Opposite octaves are intentionally equivalent. Raw deviation preserves the octave difference for diagnosis.

The table uses backing-reduced estimates from the original recordings. Replay windows are approximately the browser window duration and use the exact released guide. Offset sweeps advance the replay sampling window relative to the guide. The center score uses the same source material that went into guide creation, so it primarily tests implementation consistency.

| Track | Scorable frames | Near-octave disagreements* | Score before → after level gate | −40 ms | +40 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| My Name Is Yoav | 1,978 | 76 | 98 → 98 | 71 | 86 |
| נוסע ברכבי | 501 | 24 | 99 → 99 | 73 | 79 |
| בואי תמי | 802 | 97 | 99 → 99 | 24 | 33 |

\* Raw detector and guide differed by one octave within 75 cents. This comparison alone cannot assign the error to either estimator. The guide covers roughly **45%, 48%, and 17%** of these recordings respectively. The timing sweeps preserve the current scoring offset calculation because physical-device measurements are required to justify changing it.

## Recovering missing words

The first alignment pass can lose words when forced tokens stick to a clip boundary, the two audio views disagree, or confidence is low. The gap pass retries with altered clip margins and nearby supplied lyric context where available. It requires both views to reach **0.25** token confidence and agree within **140 ms** on start and **180 ms** on end. It keeps every published timing and accepts only proposals inside the cue and compatible with its existing and neighboring word spans.

Coverage rose from **1,127 to 1,369 of 2,038 words** across 11 tracks, or **55.3% → 67.2%**. The 13 existing phrase landmarks still measure **113 ms** English and **123 ms** Hebrew MAE after alignment. Those landmarks do not verify the added interior-word boundaries. The candidate views share a recording and model. Since v1.4.2, ambiguous words receive visibly marked display estimates from a separate timing pass. [Visual coverage and limits](alignment.md#visual-coverage-in-v142)

### Reproduce

```sh
npm test
python scripts/check_vocals.py 871b19eb9f0c --diagnostics
python scripts/check_vocals.py f7977cf48f93 --diagnostics
python scripts/check_vocals.py 4f4a84b97183 --diagnostics
python -m unittest discover -s tests -p "test_word_timing.py"
```

To stage a gap pass, use the existing local model and run `python -m scripts.align_words --fill-gaps <song-id>`. Review the draft before publishing. Album Manager's **Align words** uses gap recovery when a draft has existing word timings.
