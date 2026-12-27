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
| Rootha's voice | a voice on the tablet | Android TextToSpeech: works offline only if an offline English voice is installed (Settings → For grown-ups lists each voice, and marks the ones that need the internet) |

## Needs the internet (through the Spell Car server)

Providers, keys and today's status: [BACKENDS.md](BACKENDS.md).

| feature | without internet when the app starts | internet goes away while she plays |
|---|---|---|
| Story Time | the tile is hidden, so her **saved** stories can't be reached either (gap; offline stories are planned, see BACKENDS.md) | "The story got lost on the way", then she can try again |
| ✨ AI picture, repaint a drawing | the button is hidden | "The magic paint didn't work this time" |
| Making a **new** magic movie | the button is hidden | "The movie magic didn't work"; movies already made still play |
| Downloading Rootha's movies | the ones already on the tablet play | the rest download next time |
| Cloud voice | the tablet's voice speaks | the tablet's voice speaks |

## In-flight Wi-Fi is worse than none

A captive network accepts a request and never answers. Before this audit a cloud-voice line then waited 60 seconds in
silence, for every line. Now a line waits at most 4 seconds, the tablet says it, and for the next minute lines go
straight to the tablet. **Airplane mode with Wi-Fi off is still the best setting for the flight.**

## Before a flight

1. Install the newest APK over the old one (her data is kept).
2. With Wi-Fi on, open the app once and leave it open until Rootha's movies and her magic movies have downloaded.
3. Turn airplane mode on, open the app, and check that Rootha talks (For grown-ups → 🔊 Test voice).
4. Take a Backup (For grown-ups → Backup).

## How it stays true

- `tests/smoke.py` plays every game in the tablet build and fails if any request leaves the tablet for anything but the
  Spell Car server ("left the tablet: …").
- `voice_never_hangs_on_plane_wifi` holds a request open forever and checks that Rootha still talks.
