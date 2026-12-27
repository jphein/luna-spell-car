# Luna's Spell Car — the 🐉 Dragon level

Ordered by JP on 2026-12-26 17:09: "design an even more advanced level". Builds on the
[age-6 version](2026-12-26-age-6-version.md) and its 🚀 rocket level.

## Intent
A third step in every mini game, above 🚀 rocket, that she has to **earn**. Name: **Dragon level** 🐉, because
dragons are the grandest thing in her deck and 🐉 (Unicode 6) shows on old Android tablets. Its color is purple.

## Unlocking it
- **Rocket games:** 3 rocket wins in that game opens its Dragon level (`stats.rocket[g] >= 3`). Each game opens on
  its own, so there is always a next one to reach.
- **Dragon Party and Spell Words** (no rocket): 10 stars earned in that game, the same as reaching its level 2.
- Opening is celebrated once ("Dragon level is open!"), and the game's intro then says how to get there.

## The button: a third state, not a second button
The top-bar 🚀 cycles **normal → 🚀 → 🐉 → normal**. Before it is earned it behaves exactly as today. Dragon Party and
Spell Words show the button only once earned: **normal → 🐉 → normal**. When 🐉 is earned but not on, the button
wears a small 🐉 badge. A second button would not fit: home, rocket, voice and stars already take about 335px of a
360px screen (the title has its own line).

Dragon sits **on top of** rocket: with 🐉 on, `rocketOn(g)` stays true and `dragonOn(g)` is also true, so dragon
stars count as rocket wins too, and as dragon wins.

## The games
No new time pressure anywhere. A wrong answer only says "try again"; no star, prize or level is ever taken away.
Every prompt is spoken and every question is shown with pictures, dots or signs.

| Game | 🚀 Rocket today | 🐉 Dragon adds | Practises |
|---|---|---|---|
| Window Magic | one wished card: fill its circles, cast it | Rootha wishes for **two** cards: fill both sets of circles (9 mana at most), then cast | adding two numbers |
| Count the Mana | "You have 2, it costs 5, how many more?" | "You have 7, it costs 4. How many are **left**?" Tap 4 circles to spend them, count the rest | taking away |
| Memory Match | pair a picture with its cost signs | pair two cards whose costs **make 7** (2+5, 3+4); each shows picture and signs | number bonds |
| Magic Fog | a zoomed peek slowly zooms out | the peek is **upside down**, with four pictures to choose from | turning a shape in your head |
| Who Wins? | two friends attack: add their powers | one friend is short: **pick the helper** (of two) whose red dots make enough | missing part, comparing |
| Rootha Says | two moves in a row | **three** moves in a row | following three steps |
| Mana Bubbles | pop the glowing circle's color | see the color recipe, then it **hides**; pop from memory, tap the circles to peek again | remembering an order |
| Faerie Pop | catch the called color (blue or red) | a purple faerie joins and the call is **"not blue!"**: catch the other two; it changes halfway | holding back |
| Treasure Catch | fill the chest with exactly the number; coins 1–3 | **make ten:** every chest holds 10 and starts partly full; coins 1–5; too many returns it to where it started | making ten |
| Spell Echo | copy the colors backwards | backwards, and **skip the gold** ones (starting with three) | memory with a rule |
| Dragon Party | (no rocket) | 8 or 9 mana, and invite **exactly three** friends | two goals at once |
| Spell Words | (no rocket) | **listen only:** 4-letter word, a 🐉 hides the picture; after two misses the picture and a faint letter return | spelling by ear |

Faerie Pop keeps its existing round timer, no faster than rocket.

## Dragon prizes
A **dragon win** is one star-earning moment with 🐉 on. Wins add up across games.

| Wins | Prize |
|---|---|
| 1 | 🐉 "Dragon Friend" celebration |
| 5 | 💜 purple heart stamp in Art Studio |
| 12 | 💜 Amethyst app colors (light and dark) |
| 20 | 🐉 baby dragon accessory for creatures |
| 35 | 🐉 dragon stamp in Art Studio |
| 50 | 👑 Dragon Queen crown celebration |

The Star Map gets a "🐉 Dragon prizes" shelf above the rocket prizes, and a game's trophy card gets a 🐉 after 5 dragon
wins there. Prizes never appear in the Star Shop until earned.

## Data
`luna_stats.dragon` (which games have 🐉 on) and `luna_stats.dwins` (wins per game). Both ride in Backup with `stats`;
Restore keeps the higher `dwins`, as it does for `rocket`. Unlocks are computed from wins, so there is nothing else to
save.

## Goals, non-goals, anti-goals
- Goals: a real reach in all 12 games; playable without reading; big taps (≥ 52px); offline; 🚀 and normal unchanged.
- Non-goals: no version bump or release, no new card art, no server changes.
- Anti-goals: countdowns or speed-ups, anything lost on a wrong answer, a locked-out easier level, reading-only rules.

## Build plan
1. **Core:** `DRAGON[gameId] = { restart }`, `dragonOn(g)`, the three-state button, unlock, prizes, Star Map, Restore,
   with **Dragon Party** as the example game. Test `dragon_tier_core`.
2. One PR per rocket game, each based on the core branch, each with its test first: Window Magic, Count the Mana,
   Memory Match, Magic Fog, Who Wins?, Rootha Says, Mana Bubbles, Faerie Pop, Treasure Catch, Spell Echo.
3. Spell Words last.

**Size:** `web/app.html` is 361 KB of its 400 KB budget: about 6 KB for core and 2 KB per game.
