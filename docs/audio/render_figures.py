"""Render engineering figures from released assets and recorded benchmark evidence.

This command decodes selected excerpts and renders plots. It does not run Whisper,
the full pitch analysis, or the scoring replay.
"""

import argparse
import json
from pathlib import Path
from statistics import mean
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.import_album import RATE, decode, isolate

ASSETS = ROOT / "docs/audio/assets"
PURPLE = "#a855f7"
PALE = "#e9d5ff"
GRAY = "#a1a1aa"
EN = "871b19eb9f0c"
HE = "f7977cf48f93"

plt.rcParams.update({
    "figure.facecolor": "#000000", "axes.facecolor": "#000000",
    "text.color": "#fafafa", "axes.labelcolor": "#e4e4e7",
    "axes.edgecolor": "#3f3f46", "xtick.color": "#d4d4d8",
    "ytick.color": "#d4d4d8", "grid.color": "#343039",
    "font.family": "DejaVu Sans", "font.size": 10,
})


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf8"))


def save(figure, name):
    target = ASSETS / f"{name}.webp"
    with (ASSETS / ".figure.png").open("w+b") as png:
        figure.savefig(png, format="png", dpi=126, bbox_inches="tight", pad_inches=.18)
        png.seek(0)
        Image.open(png).convert("RGB").save(target, quality=84, method=6)
    (ASSETS / ".figure.png").unlink()
    plt.close(figure)


def recording(song):
    ref = load("public" + song["ref"])
    master, backing = (decode((ROOT / ("public" + song[role]["url"])).read_bytes())
                       for role in ("original", "back"))
    lag = round(ref["offset"] * RATE)
    aligned = np.pad(master, (max(0, -lag), len(backing)))[max(0, lag):][:len(backing)]
    return ref, aligned, backing, isolate(master, backing, lag)


def waveform(ax, samples, a, b, color):
    """Plot min/max envelope per bucket to retain transient peaks."""
    x = samples[round(a*RATE):round(b*RATE)]
    block = 160
    bins = x[:len(x)//block*block].reshape(-1, block)
    times = a + (np.arange(len(bins)) + .5)*block/RATE
    ax.fill_between(times, bins.min(axis=1), bins.max(axis=1), color=color)
    ax.grid(alpha=.55)
    ax.set_xlim(a,b)


def format_time(ax):
    ax.set_xlabel("Instrumental timeline (s)")


def render_signal(ref, master, backing, voice):
    a, b = 2.5, 8.2
    fig, axes = plt.subplots(3, 1, figsize=(8, 4.25), sharex=True, layout="constrained")
    peak = max(np.max(np.abs(x[round(a*RATE):round(b*RATE)])) for x in (master,backing,voice))
    for ax, x, label, color in zip(axes,(master,backing,voice),
            ("Original, aligned", "Instrumental", "Vocal estimate"),(PALE,GRAY,PURPLE)):
        waveform(ax,x,a,b,color)
        ax.set(ylim=(-peak,peak), ylabel=label)
    format_time(axes[-1])
    fig.suptitle("Same clock, same amplitude scale", fontweight="bold")
    save(fig,"waveform-comparison")

    fig, axes = plt.subplots(2, 1, figsize=(8, 4.1), sharex=True, layout="constrained")
    images = []
    for ax,x,label in zip(axes,(master,voice),("Aligned original", "Vocal estimate")):
        f,t,z = signal.stft(x[round(a*RATE):round(b*RATE)],RATE,nperseg=320,noverlap=240)
        images.append(ax.pcolormesh(a+t,f/1000,20*np.log10(abs(z)+1e-6),cmap="magma",
                                    vmin=-72,vmax=-24,shading="auto"))
        ax.set(ylim=(0,7),ylabel="Frequency (kHz)", title=label, xlim=(a,b))
    fig.colorbar(images[-1], ax=axes, label="STFT magnitude (dB re 1)")
    format_time(axes[-1])
    save(fig,"vocal-spectra")

    fig, ax = plt.subplots(figsize=(8, 2.6), layout="constrained")
    pitch = np.array(ref["pitch"],dtype=float)
    t = np.arange(len(pitch))*.04
    selection = (t>=a)&(t<=b)
    notes = pitch[selection]
    notes[notes==0] = np.nan
    ax.step(t[selection],notes,where="post",linewidth=1.6,color=PURPLE)
    ax.set(xlim=(a,b), ylabel="MIDI note", title="Released guide pitch · 40 ms frames")
    ax.grid(alpha=.7)
    format_time(ax)
    save(fig,"pitch-curve")


def render_marks(ident, ref, voice, cache):
    english = ident == EN
    target = "onset-review-en" if english else "onset-review-he"
    cached = cache / ("manual-0.png" if english else "manual-3.png")
    if cached.is_file():
        # Preserve the original hand-marking views and their exact time axes.
        image = Image.open(cached).convert("RGB")
        image.thumbnail((1120, 1450), Image.Resampling.LANCZOS)
        image.save(ASSETS / f"{target}.webp", quality=83, method=6)
        return
    rows = list(enumerate(ref["lines"]))[1:9] if english else list(enumerate(ref["lines"]))[1:]
    fig, axes = plt.subplots(len(rows), 1, figsize=(10,len(rows)*1.42))
    for ax,(i,(a,_,_)) in zip(axes,rows):
        start = max(0,a-1)
        f,t,z = signal.stft(voice[round(start*RATE):round((a+1.35)*RATE)],RATE,nperseg=320,noverlap=240)
        ax.pcolormesh(start+t,f,20*np.log10(abs(z)+1e-6),vmin=-67,vmax=-28,cmap="magma",shading="auto")
        ax.set(xlim=(start,a+1.35),ylim=(0,6500),yticks=[],ylabel=str(i),
               xticks=np.arange(np.ceil(start*5)/5,a+1.35,.2))
        ax.grid(axis="x",alpha=.35)
    fig.tight_layout(pad=.4)
    save(fig,target)


def render_benchmark(english, hebrew, landmarks):
    fig, axes = plt.subplots(2,1,figsize=(8,4.7),sharex=True,layout="constrained")
    for ax,(ident,ref,title) in zip(axes,[(EN,english,"English"),(HE,hebrew,"Hebrew")]):
        samples=[]
        for cue, hand in landmarks[ident].items():
            old=ref["lines"][int(cue)][0]
            first=next((row for row in ref["words"].get(cue,[]) if row[0]==0),None)
            samples.append((cue,round(1000*(old-hand)),round(1000*((first[1] if first else old)-hand)),first is not None))
        labels,before,after,supported=zip(*samples)
        y=np.arange(len(samples))
        ax.axvline(0,color="#71717a",linewidth=.8)
        ax.scatter(before,y-.16,marker="x",label="Legacy cue",color=GRAY)
        ax.scatter(after,y+.16,facecolors=[PURPLE if valid else "#000000" for valid in supported],
                   edgecolors=PURPLE,label="Released timing")
        ax.set(yticks=y,yticklabels=labels,ylabel="Cue index",
               title=f"{title} · MAE {mean(map(abs,before)):.0f} → {mean(map(abs,after)):.0f} ms")
        ax.invert_yaxis()
        ax.grid(axis="x",alpha=.55)
    axes[0].legend(loc="lower left",facecolor="#000000",edgecolor="#3f3f46",labelcolor="#fafafa")
    axes[-1].set_xlabel("Signed onset error vs. hand-marked landmark (ms)")
    save(fig,"synchronization-errors")


def render_words(ref, voice, landmarks):
    cue = 1
    a,b,text = ref["lines"][cue]
    words = text.split()
    timings = ref["words"][str(cue)]
    fig, axes = plt.subplots(2,1,figsize=(8,3.1),sharex=True,layout="constrained")
    start,end = a-.35,b+.12
    waveform(axes[0],voice,start,end,GRAY)
    axes[0].set_ylabel("Residual")
    for idx,begin,stop in timings:
        axes[1].broken_barh([(begin,stop-begin)],(.24,.52),facecolors=PURPLE,edgecolors="#000000")
        axes[1].text((begin+stop)/2,.50,words[idx],ha="center",va="center",color="#000000",fontsize=8)
    axes[1].set(ylim=(0,1),yticks=[],ylabel="Words",xlim=(start,end))
    for ax in axes:
        ax.axvline(a,color=GRAY,linestyle="--",linewidth=1)
        ax.axvline(landmarks[EN][str(cue)],color=PALE,linestyle=":",linewidth=1.6)
    axes[0].set_title("Released word spans · dashed legacy cue · dotted manual onset")
    format_time(axes[-1])
    save(fig,"forced-alignment")


def render_latency():
    """Plot the already measured scores in the diagnostics report."""
    report = (ROOT / "docs/audio/diagnostics.md").read_text(encoding="utf8")
    tracks = [("My Name Is Yoav", "My Name Is Yoav", PURPLE, "o"),
              ("נוסע ברכבי", "Nosea Berekhbi", PALE, "s"),
              ("בואי תמי", "Boi Tami", "#c084fc", "D")]
    rows = {parts[0].strip(): parts for line in report.splitlines() if line.startswith("|")
            for parts in [line.split("|")[1:-1]] if len(parts) == 6}
    fig, ax = plt.subplots(figsize=(8, 3.55), layout="constrained")
    for title, label, color, marker in tracks:
        score, earlier, later = rows[title][3:]
        center = int(score.rsplit("→", 1)[1])
        ax.plot([-40, 0, 40], [int(earlier), center, int(later)], color=color,
                marker=marker, linewidth=1.5, alpha=.93, label=label)
    ax.set(title="Scoring sensitivity to replay window displacement",
           xlabel="Replay-window displacement from guide (ms)",
           ylabel="Score (out of 100)", xticks=[-40, 0, 40], ylim=(0, 106))
    ax.grid(alpha=.55)
    ax.legend(loc="lower center", ncols=3, facecolor="#000000",
              edgecolor="#3f3f46", labelcolor="#fafafa", fontsize=9)
    save(fig, "latency-sensitivity")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spectrogram-cache", type=Path, default=ROOT / ".cache")
    args=parser.parse_args()
    ASSETS.mkdir(parents=True,exist_ok=True)
    catalog={row["id"]:row for row in load("public/catalog.json")}
    landmarks=load("tests/lyrics-onsets.json")
    english,_,_,english_voice=recording(catalog[EN])
    hebrew,master,backing,voice=recording(catalog[HE])
    render_marks(EN,english,english_voice,args.spectrogram_cache)
    render_marks(HE,hebrew,voice,args.spectrogram_cache)
    render_signal(hebrew,master,backing,voice)
    render_benchmark(english,hebrew,landmarks)
    render_words(english,english_voice,landmarks)
    render_latency()


if __name__ == "__main__":
    main()
