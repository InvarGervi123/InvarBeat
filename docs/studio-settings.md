# Studio settings reference

Open **Site settings** in [Studio](studio.md). This table follows the fields in [the schema](../src/site-schema.json). Advanced fields require the Advanced switch. Reset removes a stored value. Device language, theme and calibration preferences override the corresponding starting values.

The public document is `public/site.json`. Its integer version is 1. The `values` object contains global differences and `songs` maps song IDs to override objects. Studio migrates flat version 0 settings on import. Unknown keys, invalid types, missing songs, unavailable uploaded assets and unsupported versions are rejected. Asset settings accept the built-in logo or a Studio-staged image. Colors use six hexadecimal digits. All numbers are integers.

A minimal example follows.

```json
{ "version": 1, "values": { "gate": -45, "accent": "#bd92ff" }, "songs": {} }
```

Scoring weights are normalized by their sum. The pitch tolerance is the full-credit band after octave folding. Credit falls to zero over the next 75 cents. One semitone equals 100 cents. Changes in tolerance, attack, relative weight inputs, gate or clarity create a separate comparison group. Older history remains readable. Volume affects karaoke playback, while mixVoice affects the downloadable combined WAV. The recording bitrate is a browser request.

## Identity

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `brand` | Header and app name | InvarBeat | 1–24 characters | Global | Basic |
| `logo` | Header logo | /logo.svg?v=1.3.1 | Built-in or uploaded | Global | Basic |
| `favicon` | Browser tab icon | /logo.svg?v=1.3.1 | Built-in or uploaded | Global | Basic |
| `pwa` | Installed app background | #000000 | #RRGGBB | Global | Basic |
| `display` | Installed window style | standalone | standalone, minimal-ui, browser | Global | Basic |
| `language` | Initial language | auto | auto, en, he | Global | Basic |
| `dark` | Start in dark mode | false | true, false | Global | Basic |

## Design

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `accent` | Primary button color | #a855f7 | #RRGGBB | Global | Basic |
| `lightInk` | Active icons in light mode | #6b21a8 | #RRGGBB | Global | Basic |
| `paper` | Light page background | #f5f5ef | #RRGGBB | Global | Basic |
| `night` | Dark page background | #000000 | #RRGGBB | Global | Basic |
| `font` | Preferred typeface | Outfit | Outfit, Heebo, system | Global | Basic |
| `radius` | Control corners (px) | 12 | 0–24 | Global | Advanced |
| `spacing` | Base padding (px) | 16 | 12–20 | Global | Advanced |
| `icon` | Icon size (1/16 em) | 21 | 16–24 | Global | Advanced |
| `width` | Desktop width limit (px) | 980 | 820–1360 | Global | Advanced |
| `mobile` | Mobile navigation | both | both, icons, text | Global | Basic |
| `motion` | Animate control transitions | true | true, false | Global | Basic |

## Home

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `titleEn` | English heading | Karaoke | 1–120 characters | Global | Basic |
| `titleHe` | Hebrew heading | קריוקי | 1–120 characters | Global | Basic |
| `introEn` | English introduction | Choose a track to listen or sing. | 1–120 characters | Global | Basic |
| `introHe` | Hebrew introduction | בחרו שיר להאזנה או לשירה. | 1–120 characters | Global | Basic |
| `browseEn` | English browse button | Browse all songs | 1–120 characters | Global | Basic |
| `browseHe` | Hebrew browse button | לכל השירים | 1–120 characters | Global | Basic |
| `libraryEn` | English library menu | Music Library | 1–120 characters | Global | Basic |
| `libraryHe` | Hebrew library menu | ספריית מוזיקה | 1–120 characters | Global | Basic |
| `picks` | Featured rows (0 hides list) | 5 | 0–30 | Global | Basic |
| `heroFirst` | Show introduction above songs | true | true, false | Global | Basic |
| `recordsFirst` | Place records before library in menus | false | true, false | Global | Basic |

## Karaoke

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `highlight` | Lyric sweep | #a855f7 | #RRGGBB | Global | Basic |
| `lyricSize` | Active lyric scale (%) | 100 | 80–145 | Global | Basic |
| `guide` | Upcoming pitch notes | #a855f7 | #RRGGBB | Global | Basic |
| `trace` | Live microphone trace | #ffffff | #RRGGBB | Global | Basic |
| `padding` | Extra MIDI notes at each graph edge | 0 | 0–12 | Global | Advanced |

## Scoring

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `tolerance` | Full pitch credit (cents) | 50 | 10–100 | Global and song | Basic |
| `attack` | Attack window (ms) | 200 | 80–480 | Global and song | Advanced |
| `pitchWeight` | Pitch weight | 60 | 1–100 | Global | Advanced |
| `timingWeight` | Timing weight | 30 | 0–100 | Global | Advanced |
| `durationWeight` | Sustain weight | 10 | 0–100 | Global | Advanced |

## Microphone

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `gate` | Reject below RMS (dBFS) | -48 | -65–-25 | Global | Basic |
| `clarity` | Minimum pitch confidence (%) | 75 | 55–98 | Global | Advanced |
| `latency` | Initial compensation (ms) | 80 | 0–500 | Global | Basic |

## Media

| Key | Control | Default | Allowed | Scope | Mode |
|---|---|---|---|---|---|
| `volume` | Backing volume (%) | 100 | 5–100 | Global and song | Basic |
| `preload` | Prepare alternate mix on play | true | true, false | Global | Basic |
| `refCache` | Reference request policy | no-cache | no-cache, no-store, default | Global | Advanced |
| `downloads` | Show source download button | true | true, false | Global | Basic |
| `bitrate` | Requested recording rate (kbps) | 160 | 64–256 | Global | Advanced |
| `mixVoice` | Voice gain in WAV mix (%) | 100 | 25–180 | Global | Advanced |
