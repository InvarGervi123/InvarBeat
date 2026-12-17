# Offline signal processing

[Audio engineering](README.md) · [Playback and scoring](runtime.md) · [Alignment and benchmarks](alignment.md)

## Decode and match the pair

[The importer](../../scripts/import_album.py) keeps the original file bytes and uses a separate analysis signal. SoundFile decodes to floating point PCM. The channel mean produces mono, and SciPy polyphase resampling puts both recordings on a **16 kHz** analysis clock.

A normalized filename match proposes an original and instrumental pair. Three instrumental excerpts centered at **18%, 50% and 82%** are tested independently. Each window is the shorter of **6 seconds** or **one quarter of the instrumental**. For instrumental excerpt $c$ and original slice $v_{i:i+L}$, the implementation chooses the valid position $i$ with the largest absolute FFT cross-correlation. It then reports the normalized strength at that peak.

$$
i^*=\underset{i}{\arg\max}\left|\sum_{n=0}^{L-1}v[i+n]c[n]\right|,
\qquad
r=\frac{\left|\sum_n v[i^*+n]c[n]\right|}{\lVert v_{i^*:i^*+L}\rVert_2\lVert c\rVert_2+10^{-8}}
$$

The three rounded strengths must exceed **0.15**, and their lags must span less than **25 ms**. The median lag becomes the signed offset $\Delta$ in seconds. For example, INVAR and TOXIC have a median lag of **+1,144 samples**, or **+71.5 ms**, at 16 kHz. Positive lag means the original runs later on its file clock, so $t_{original}=t_{backing}+\Delta$. A fixed offset assumes a shared arrangement and speed. Alternate masters, time stretching and weak correlation can defeat pairing.

![Aligned original, instrumental and vocal estimate for one excerpt, plotted on the same amplitude scale](assets/waveform-comparison.webp)

The plot uses **2.50–8.20 s** of נוסע ברכבי on the instrumental clock. Each filled column covers the minimum and maximum within a **10 ms** bucket. The three panels share one amplitude scale.

## Reduce the backing

The importer crops or zero-pads the original using the measured lag. It computes one-sided Hann STFTs of the aligned original $X$ and backing $B$, with **1,024 samples** per window, **768** overlap and **256** hop at 16 kHz. This gives a **64 ms** window, **16 ms** hop and **15.625 Hz** bin spacing.

$$
g=\operatorname{median}_{|B|>0.004}\frac{|X|}{|B|},
\qquad
M=\operatorname{clip}\!\left(1-\frac{1.16\,g\,|B|}{|X|+10^{-7}},\,0,\,1\right)
$$

When the backing magnitude never exceeds 0.004, $g=1$. Inverse STFT of $MX$ reconstructs the backing-reduced vocal estimate using the original mix's phase. Shared harmonics, reverberation and backing differences can leave residual accompaniment or attenuate vocals.

![Comparative spectrograms of the aligned original and backing-reduced signal](assets/vocal-spectra.webp)

These display spectrograms show the same excerpt with **320 samples**, **240 overlap** and a **5 ms hop**, using one magnitude color scale. The display STFT differs from the **1,024-sample** processing STFT.

## Build the reference pitch curve

1. Praat autocorrelation searches **78–900 Hz**, using a **40 ms** time step, silence threshold **0.075** and voicing threshold **0.56**. The importer assigns each estimate to its 40 ms frame and rounds to integer MIDI. Zero indicates an unscored frame.
2. [Pitch review](../../scripts/review_pitch.mjs) takes a **684-sample** window at **16 kHz**, about **42.75 ms**, centered on the frame. Pitchy must agree with Praat within **0.75 semitones modulo 12** at that center and at least one neighboring window shifted by **±240 samples**, or **±15 ms**.
3. A song needs at least **25 surviving pitch frames** for a verified karaoke reference. The published guide uses the Praat MIDI estimate for surviving frames.

$$
m=69+12\log_2(f/440)
$$

![Published MIDI pitch for the Hebrew excerpt, with gaps through unscored frames](assets/pitch-curve.webp)

The curve is the released guide for the same excerpt. Gaps indicate frames excluded by the pipeline. Integer pitch, voicing rejection and octave folding make this guide specific to the scoring system.

[Reproduce the figures](alignment.md#reproduce-the-evidence)
