# Luna's Spell Car — magic with no internet, and sweet surprises

Ordered by JP 2026-12-26 17:09-17:12 (via Sen), widened 17:2x by JP #6143 ("what about the other magic AI features?").
Flow 6c3c15a6. Luna is 6, "really smart", and flies the next day: the tablet will have no internet.
Approved by standing instruction (design doc, then build); calls marked † are the lane's and easy to flip.

## Why
Movie Magic, Story Time, AI pictures and the magic paintbrush all needed a paid outside service. Those are off, so she
met hidden buttons and "it didn't work". On a plane that would be every time.

## Slice 1: magic that always works
Rule: **the tablet makes the magic by itself, at once; a server result is a bonus.** No feature hides or fails offline.

| Feature | On the tablet, always | When a server answers |
|---|---|---|
| Make it move (cards, creatures, paintings) | a 9-second living picture: creatures hop and dance in front of their scene; card art and paintings sway, with a moving camera, light and sparkles | the real clip replaces it |
| Story Time | a story pack: plots × places × her chosen friends, with a mana sum to count | the server's story |
| AI picture | a painted scene of her creature that follows her magic words; new every tap | the server's picture |
| Magic paintbrush | four styles in turn: rainbow glitter, stained glass, starry night, neon; her own drawing is kept | the server's repaint |
| Rootha's movies | bundled in the family's own APK at build time | synced as today |

If the server fails once for a feature, that feature stays on the tablet's own magic until the app restarts.

### Approaches
1. **Generators on the tablet (picked).** Works for creatures she has not invented yet; tiny; nothing to host.
2. **A pack pre-made on the fleet's GPUs.** Prettier, but only covers prompts we guess (18 kinds × 3 colors × words), and
   adds many MB. Kept as an upgrade: ready-made art can be added later behind the same buttons.
3. **Route the server to forge-gateway.** Right for home, useless on a plane. Belongs with the server provider table
   (lane luna-spellcar); the app needs no change for it.

### Family movies and privacy
The repository, its CI builds and releases are public; Rootha's shorts are private. They are copied into the APK only
when the person building sets `SPELLCAR_APK_SHORTS=<folder>` (same layout as the server's `SHORTS_DIR`). The files land in
gitignored `android/assets/`. CI never sets it. An APK built that way must not be published.

## Slice 2: Sky Trip and hidden rewards
**✈️ Sky Trip** is a new game: a flight of six clouds. Each cloud asks one spoken puzzle with picture answers: what comes
next, how many altogether, which is different, who am I (riddles), which is the biggest, and a memory peek. A right answer
opens a present with a **sky friend** she doesn't have yet. Wrong answers say "try again"; nothing is lost; no timer.
- **Album:** 24 sky friends, shown as ❓ until found, each says its name.
- **End-of-flight surprise:** landing party with a postcard of her own creature on the plane, kept in Art Studio.†
- **Prizes:** 8 friends → a little airplane for creatures; 16 → Sunset sky app colors; 24 → captain's medal.
- **Secret level:** a quiet moon appears in the sky after the first landing. Tapping it opens the Night Flight, with
  harder puzzles (two-step sums, longer patterns) and two presents at the end.
- **Three new secrets** in My Spellbook: the little plane that crosses the home screen, the moon, and a barrel roll
  (tap the plane five times).†
It is a plane adventure in name and pictures only, so it is just as good after the trip.

## Goals, non-goals, anti-goals
- Goals: all of it in airplane mode, by voice and pictures alone, taps ≥ 52px, 5-10 minutes of new things per flight.
- Non-goals: version bump or release, server and Worker code, new card art.
- Anti-goals: anything private in a public build; pressure, streaks or loss; a button that leads to "sorry".

## Data and size
`luna_alive` (which pictures she has made move) and `luna_sky` (friends, flights) are saved and go in Backup/Restore.
Words and puzzles live in `web/pack.json`, embedded at build time like `cards.json`, so `app.html` keeps room for the
🐉 Dragon level (spec: about 26 KB).

## Left to the builder
Exact wording, animation details, puzzle number ranges.
