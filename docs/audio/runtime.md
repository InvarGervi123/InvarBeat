# Playback, scoring and recording

[Audio engineering](README.md) · [Offline processing](dsp.md) · [Alignment and benchmarks](alignment.md)

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#000000","primaryColor":"#181022","primaryTextColor":"#fafafa","primaryBorderColor":"#a855f7","lineColor":"#a855f7","edgeLabelBackground":"#181022"}}}%%
flowchart LR
    B["Instrumental media"] --> Out["Headphones or speakers"]
    B --> Clock["HTMLMediaElement.currentTime"]
    O["Original media"] --> Offset["Subtract original offset in preview"] --> Lyrics["Select cue and paint word progress"]
    Clock --> Lyrics
    Clock --> Frame["Select latency-compensated 40 ms frame"]
    Mic["Microphone stream"] --> Analyser["2048 samples and Pitchy"]
    Analyser --> Frame
    Guide["Published guide pitch"] --> Frame
    Frame --> Score["Pitch, timing and duration"]
    Mic --> Record["MediaRecorder segments"]
    Clock --> Record
    Record --> WAV["48 kHz PCM WAV"]
    B --> WAV
```

## Clock domains and mix switching

| Task | Clock or mapping |
| --- | --- |
| Karaoke playback and word animation | Instrumental element's `currentTime` |
| Lyrics in original preview | Original element's `currentTime` minus the signed pair offset |
| Preview source change | Add the offset going to the original and subtract it going to the instrumental, then clamp to the target duration |
| Microphone score | Instrumental media clock minus acoustic latency and half an analyser window |
| Recording export | Segment start and end on the backing clock with acoustic latency trimmed from the captured waveform |

[Mix switching](../../src/mix.ts) prepares the target while the outgoing mix plays. It seeks if the difference exceeds **10 ms**, waits for seek and media readiness, then checks the outgoing clock again. It reseeks when the new difference exceeds **80 ms**. Volume, mute and playing state carry over. Readiness waits have an **8 s** timeout. Browser seek resolution, buffering and autoplay policy affect the handover, and an original-only intro maps to the beginning of the instrumental.

## Microphone analysis and calibration

[Web Audio input](../../src/audio.ts) creates an `AudioContext` at the browser's negotiated rate. It reads **2,048 samples** from an analyser, about **42.67 ms** at 48 kHz or **46.44 ms** at 44.1 kHz. The shared detector sets Pitchy's internal volume parameter to **−42 dB**, requires **clarity ≥ 0.75**, and accepts **70 Hz ≤ f < 1,100 Hz**. Live scoring additionally uses an explicit RMS floor of **−48 dBFS**. The optional panel shows the raw candidate and its rejection reason. [Microphone diagnostics](diagnostics.md) The pitch analysis connection ends at the analyser. The microphone has no monitor path to the speakers.

Pitchy 4.1.0 uses the McLeod pitch method with FFT autocorrelation. For a window of $W$ samples and candidate lag $k$, its normalized square difference function is

$$
\operatorname{NSDF}(k)=
\frac{2\sum_{n=0}^{W-k-1}x[n]x[n+k]}
{\sum_{n=0}^{W-k-1}\left(x[n]^2+x[n+k]^2\right)}.
$$

Pitchy selects the first key maximum reaching **90%** of the highest key maximum, then refines the peak with a parabola through its neighboring samples. The refined lag $\hat{k}$ gives $f=F_s/\hat{k}$, and the interpolated peak gives clarity, capped at one. The **90%** relative peak criterion is internal to Pitchy. The app's **0.75** clarity gate is applied to the resulting observation. Pitchy implements its volume parameter as an RMS threshold of $10^{-42/10}$ for normalized input, so the parameter should not be read as a conventional $20\log_{10}$ amplitude threshold. [Pinned Pitchy implementation](https://cdn.jsdelivr.net/npm/pitchy@4.1.0/index.js)

Calibration emits three **950 Hz** pulses. Each pulse lasts up to **100 ms**. The app polls on a nominal **5 ms** timer and compares the maximum absolute value over the newest **512 samples** with the larger of **0.025** and **4×** the measured background peak. It accepts three detections within **0–500 ms** of their scheduled starts with a spread of at most **60 ms**, then stores the median. The default is **80 ms**. This is a browser-observed acoustic delay estimate. It includes device routing and polling effects, and Bluetooth latency, room acoustics and browser clock quantization can reduce precision.

With calibrated delay $d$ in seconds and analyser sample rate $F_s$ in Hz, the gameplay frame is

$$
i=\left\lfloor\frac{t_{backing}-d-2048/(2F_s)}{0.04}\right\rfloor.
$$

This adjustment applies to measured pitch. Lyrics follow the media clock directly.

## Score

[Scoring version 2](../../src/core.ts) converts the player pitch to fractional MIDI and folds note distance into the nearest octave. Let $e=|m_{player}-m_{guide}|\bmod 12$ and $\delta=\min(e,12-e)$, in semitones. For a scorable frame the credit is

$$
q_i=\operatorname{clip}\!\left(\frac{1.25-\delta_i}{0.75},0,1\right).
$$

Missed, rejected or unvoiced observations receive zero credit on scorable frames. Reference rests are excluded. A note is a consecutive run of the same nonzero reference MIDI value.

| Component | Definition as a percentage |
| --- | --- |
| Pitch $P$ | 100 times the mean frame credit over scorable frames |
| Timing $T$ | 100 times the mean of each note's strongest early match, $\max_j q_j\max(0,1-(j-j_0)/5)$ |
| Duration $D$ | 100 times the mean, across notes, of the fraction of frames with $q_i\ge 0.5$ |

Final score is $\operatorname{round}(0.6P+0.3T+0.1D)$, computed from the unrounded components. Timing weight reaches zero **200 ms** after a note starts. The recent pitch reading uses the trailing **25 frames**, or one second. The cumulative score uses the elapsed compensated prefix. Early saves use that prefix and are excluded from full-song bests.

The scoring system measures periodic pitch against a guide. It cannot identify a singer, distinguish the intended melody from all pitched bleed, or measure articulation or lyric correctness.

## Record and export

[MediaRecorder segments](../../src/recording.ts) follow uninterrupted playback intervals and request **160 kbps** audio in the browser's supported recording format. The segment retains the calibrated latency tail. Export decodes via an offline audio context at **48 kHz**, averages microphone channels, skips the calibrated delay in each capture, and places the result at the segment's backing-clock start. Pause time contributes no samples to the exported timeline.

The full mix applies $1/\sqrt{2}$ to the sum of mono voice and each backing channel, preserving up to stereo. A common peak-based gain $g=0.98/\max(0.98,\lVert y\rVert_\infty)$ is applied before **16-bit PCM WAV** quantization. This is peak attenuation, with no amplification of quiet takes. Both exports are assembled in browser memory and end at the saved backing position.

[Measured replay results](alignment.md#scoring-replay)
