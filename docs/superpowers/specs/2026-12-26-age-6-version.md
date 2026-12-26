# Luna's Spell Car — the age-6 version

Ordered by JP on 2026-12-26 13:15, extended 13:26 ("do it all now"). Flow row 0064c910.

## Intent
Luna is 6. She has the games for a younger child; she needs the next step in every mini game, something new to earn,
and new games at her level. She can't be assumed to read, and nothing may be scary, sad, or lost.

## Approaches to "the next level"
1. **A sixth XP level per game.** Fits the existing ladder, but needs 150 stars in a game before she sees anything new.
2. **Raise every game's level by one.** Immediate, but the old levels only change speed and counts, and there is no way back.
3. **🚀 Rocket level (picked).** A rocket button in each mini game switches on a new, harder way to play. Immediate,
   chosen by her, reversible, and independent of the 1–5 levels (which keep working underneath).

Call by the lane, easy to flip: the rocket starts **off**, and each game's spoken intro invites her to tap it.

## The next level of each game
| Game | 🚀 Rocket level | What a 6-year-old practises |
|---|---|---|
| Window Magic | Rootha wishes for one card; fill the pool with exactly its mana, then cast it | planning, counting up to a goal |
| Count the Mana | "You have 2. It costs 5. How many more?" | missing addend |
| Who Wins? | Two friends attack together: add both powers, compare with toughness | adding to 10 |
| Memory Match | Pair each card with its mana symbols (costs are unique in one board) | matching a picture to a number |
| Magic Fog | Only a zoomed-in peek of the picture, slowly zooming out | part to whole |
| Spell Echo | Copy the colors **backwards**, starting with two | working memory |
| Rootha Says | Two moves in a row, in order | following two steps |
| Mana Bubbles | Fill the circles in order: pop the color of the glowing circle | sequencing |
| Faerie Pop | Catch only the color Rootha calls (blue or red); the call changes halfway | listening, self-control |
| Treasure Catch | Fill the chest with exactly the number asked (coins worth 1, 2, 3); too many just starts a fresh chest | adding up to a goal |

Wrong answers only ever say "try again". No timers are added.

## Reward ladder
A **rocket win** is one star-earning moment with the rocket on. Wins add up across games.

| Wins | Reward |
|---|---|
| 1 | 🚀 "Rocket Rider" celebration |
| 5 | 🪐 planet stamp in Art Studio |
| 12 | Galaxy app colors |
| 20 | 🚀 rocket accessory for creatures |
| 35 | 🌠 shooting-star stamp in Art Studio |
| 50 | 🎓 Rocket Diploma |

The ladder is drawn on the Star Map. A game's trophy card gets a 🚀 after 5 wins in that game. Nothing is ever taken away.

## Two new games
- **Dragon Party** (spend all your mana): "You have 5 mana. Invite friends until it's all used!" Tap creature cards;
  their costs add up in mana dots; exactly 5 starts the party. Over is gently refused. This is the real Magic skill of
  using your mana well. 🚀 is not needed: it grows with the game's own levels (bigger numbers).
- **Spell Words** (first reading): a picture and a spoken word (cat, fox, sun, owl, …); tap letter tiles to spell it.
  Level 1 shows faint letters to match, so it works without reading; later levels hide them. Speaks letter names.

Considered and left out: a clock game (not about her deck), a maze (no Magic or number practice).

## Built how
- **Core (first slice):** `ROCKET[gameId] = { hint, restart }` registers a game; the top-bar 🚀 appears only for
  registered games; `rocketOn(gameId)` is what a game asks. Choices and wins live in `luna_stats` (`big`, `rocket`), so
  Backup carries them; Restore is fixed to keep nested per-game numbers (today it silently drops game levels, `gxp`).
- **Then one slice per game**, in parallel worktrees, each one PR with its smoke test written first (web and Android).
- New games follow the existing pattern: home tile with a drawn badge, `screens`, `GAME_NAMES`, spoken prompts, levels.

## Goals, non-goals, anti-goals
- Goals: every mini game has a next step today; playable by voice and picture; big taps (≥ 52px); offline.
- Non-goals: no version bump or release, no new card art, no server changes.
- Anti-goals: anything she can lose, a locked-out old game, reading-only instructions, pressure (streak loss, countdowns).

## Constraints
`web/app.html` under 400 KB (326 KB today); emoji only for new art (no new copyrighted art); `make test` green per PR.

## Left to the builder
Exact wording, layout inside each game screen, number ranges, and how each game draws its rocket state.
