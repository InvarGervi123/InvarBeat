# InvarBeat audio engineering

![InvarBeat purple waveform mark](../../public/icon-192.png)

InvarBeat prepares a catalog offline, then runs playback, lyric animation, microphone scoring and recording exports in the browser. This guide documents the v1.4.0 implementation and the evidence behind its timing changes.

| Guide | Contents |
| --- | --- |
| [Offline signal processing](dsp.md) | Media validation, offset estimation, vocal reduction, guide pitch and sample-rate conversions |
| [Playback, scoring and recording](runtime.md) | Media clocks, microphone calibration, scoring formulas and WAV assembly |
| [Forced alignment and benchmarks](alignment.md) | Hebrew and English alignment, mixed-direction rendering, reproducibility and measured errors |
| [Microphone diagnostics](diagnostics.md) | Live readout, controlled tone tests, clock sensitivity and lyric gap recovery |

## System architecture

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#000000","primaryColor":"#181022","primaryTextColor":"#fafafa","primaryBorderColor":"#a855f7","lineColor":"#a855f7","clusterBkg":"#100915","clusterBorder":"#6b21a8","edgeLabelBackground":"#181022","fontFamily":"sans-serif"}}}%%
flowchart TD
    subgraph Maintenance["Maintainer computer"]
        Source["Original mix, instrumental, lyric cues"] --> Import["Importer and Album Manager"]
        Import --> DSP["Pair alignment, backing reduction and guide pitch"]
        DSP --> Words["Local forced alignment and review"]
        Words --> Static["Catalog, media and timing JSON"]
    end
    subgraph Runtime["Player's browser"]
        Static --> Preview["Original and instrumental playback"]
        Static --> Game["Karaoke, word highlighting and scoring"]
        Mic["Player microphone"] --> Game
        Game --> Exports["Local history and WAV exports"]
    end
```

The release bundles media and analysis data as static assets. The offline model and Album Manager remain in the maintainer environment. Lyric animation follows the transport clock, while microphone scoring applies a separate latency correction.

[Project README](../../README.md) · [Architecture and repository contracts](../../ARCHITECTURE.md) · [Contributing](../../CONTRIBUTING.md) · [License](../../LICENSE)
