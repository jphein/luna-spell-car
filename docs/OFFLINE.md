# Offline: what works with no internet

Audited 2026-12-26 from the source (`web/app.html`, `web/build.py`, `android/`), for Luna's flight. The tablet build
(APK) is what this page is about; the claude.ai build needs the internet to open at all.

**Short version:** every game, level, lesson, reward and creature tool is inside the APK. Only features that make
something new with AI, or fetch it from the Spell Car server, need the internet, and those hide or fall back.

## Works in airplane mode

| feature | what it needs | where that lives |
|---|---|---|
| Magic School, Window Magic, Count the Mana, Who Wins?, Memory Match, Magic Fog, Spell Echo, Rootha Says, Mana Bubbles, Faerie Pop, Treasure Catch, Dragon Party, Spell Words, and all their 🚀 rocket levels | game code, card art, sounds | `index.html` in the APK: art is embedded as data URIs (`web/cards.json`), sounds are made by Web Audio |
| Star Map, Star Shop, stickers, treasures, rocket ladder, diploma, secrets, Rootha's pick | her saved progress | `localStorage` on the tablet |
| Make a Creature (drawn picture, or the "magic picture") | canvas | on the tablet |
| Art Studio, Sticker Scene, Game Night | canvas, saved drawings | on the tablet |
| Printing cards and the diploma as PDF | jsPDF | `assets/vendor/` in the APK (cdnjs only in the web build) |
| Backup and Restore | file saving | Android bridge |
| Letters on screen | Fredoka | `assets/fonts/` in the APK (Google Fonts only in the web build) |
| Magic movies and Rootha's movies **already on the tablet** | the downloaded clip | IndexedDB; Movie Night plays them |
| Rootha's voice | the built-in voice: Piper `en_GB-cori-medium` | in the APK (`PiperVoice.java`, VoxSherpa's engine-lib). If it can't load, the tablet's own Android TextToSpeech voice takes over |

## Rootha's voice

- **What it is:** the Piper voice Cori (medium), spoken on the tablet by [VoxSherpa's](https://github.com/techempower-org/VoxSherpa-TTS)
  engine-lib and sherpa-onnx, the same pair Candela uses. `tools/fetch_voice.py` downloads them at build time and checks
  each one against a SHA-256. sherpa-onnx stays on 1.x: version 2 removed espeak-ng, which Piper voices need.
- **On the tablet:** the first start unpacks the model to the app's no-backup folder, so it doesn't use up Android's
  25 MB backup of Luna's own things. A first start therefore takes longer than later ones.
- **When it can't speak:** the tablet's own voice says the line. If the voice crashes the app three times while loading, the app
  stops trying until the next install.
- **Choosing another voice** still works in For grown-ups, and that choice is kept.
- **License:** engine-lib and espeak-ng are GPL-3.0, so an APK that contains them is shared under GPL-3.0. This repo's own
  source stays MIT. The voice's recordings are public domain (LibriVox).

## Needs the internet (through the Spell Car server)

Providers, keys and today's status: [BACKENDS.md](BACKENDS.md).

| feature | without internet when the app starts | internet goes away while she plays |
|---|---|---|
| Story Time | the tile is hidden, so her **saved** stories can't be reached either (gap; offline stories are planned, see BACKENDS.md) | "The story got lost on the way", then she can try again |
| ✨ AI picture, repaint a drawing | the button is hidden | "The magic paint didn't work this time" |
| Making a **new** magic movie with Google Veo | the tablet makes its own moving picture instead (since #60) | the same; movies already made still play |
| Downloading Rootha's movies | the ones already on the tablet play | the rest download next time |
| Cloud voice (only when a grown-up picks "everywhere") | the built-in voice speaks | the built-in voice speaks |

## In-flight Wi-Fi is worse than none

A captive network accepts a request and never answers. Before this audit a cloud-voice line then waited 60 seconds in
silence, for every line. Now a line waits at most 4 seconds, the tablet says it, and for the next minute lines go
straight to the tablet. With the built-in voice, lines don't use the network at all unless a grown-up picked the cloud
voice everywhere. **Airplane mode with Wi-Fi off is still the best setting for the flight.**

## Before a flight

1. Install the newest APK over the old one (her data is kept).
2. With Wi-Fi on, open the app once and leave it open until Rootha's movies and her magic movies have downloaded.
3. Turn airplane mode on, open the app, and check that Rootha talks (For grown-ups → 🔊 Test voice).
4. Take a Backup (For grown-ups → Backup).

## How it stays true

- `tests/smoke.py` plays every game in the tablet build and fails if any request leaves the tablet for anything but the
  Spell Car server ("left the tablet: …").
- `make plane` (`tests/plane_mode.py`) runs the real APK on an Android emulator in airplane mode: it opens every screen and
  rocket level, and checks that the built-in voice makes sound.
- `voice_never_hangs_on_plane_wifi` holds a request open forever and checks that Rootha still talks.
