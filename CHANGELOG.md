# Changelog

## Unreleased
- Sky Trip: a Night Flight sum never goes past 20 any more.
- 🐉 Magic Fog dragon: an upside-down peek of the picture.
- 🐉 Who Wins? dragon: pick the helper who makes enough.
- 🐉 Rootha Says dragon: three moves in a row.
- 🐉 Treasure Catch dragon: make ten.
- 🐉 Mana Bubbles dragon: pop the colors from memory.
- 🐉 Faerie Pop dragon: pop every faerie except the color Rootha calls.
- 🗣️ All 12 Dragon games are recorded in Rootha's voice, prompts and praise, like the rest of the app.
- 🎵 Spell Echo: a tap before the first colors play is no longer a mistake.
- Mana circles stay in one row on a small phone.
- Magic Fog and Memory Match grids no longer leave one lonely tile on a row.
- 🗣️ Rootha has her own voice on the tablet: Cori, a natural British voice, built into the app. She talks with no
  internet and needs nothing installed. If it can't load, the tablet's voice takes over. The app is about 80 MB now.
- ✈️ On plane or hotel Wi-Fi that never answers, Rootha keeps talking: a cloud-voice line waits 4 seconds at most (it
  was 60, in silence, for every line), then the tablet says it. A new page, docs/OFFLINE.md, lists what works with no
  internet, and the tests now fail if any game reaches for anything outside the tablet.
- ✈️ New game Sky Trip: Captain Luna flies to six clouds. Each has a spoken puzzle with picture answers (patterns, sums,
  riddles, what doesn't belong, most and fewest, what's hiding) and a present with one of 24 sky friends. Every landing
  brings a postcard of her own creature in the plane, and friends earn prizes: an airplane for creatures, Sunset sky colors, and
  the captain's medal. It gets trickier with the game's level.
- 🌙 Three new secrets to find, and a secret level. (No spoilers here: the hints are in My Spellbook.)
- 🪄 Magic that works with no internet. The tablet now does all of this by itself, at once; a Spell Car server only makes
  it fancier, and if the server fails she still gets her magic instead of "it didn't work":
  - 🎬 Make it move: her creatures hop and dance, and cards and paintings sway and sparkle. They all join Movie night.
  - 📖 Story Time: eight built-in stories about the friends she picks, in seven places (new: ✈️ Airplane).
  - 🪄 Paint it for me: a painting of her creature that follows her magic words, new with every tap.
  - 🌟 Make my drawing magic: rainbow glitter, stained glass, starry night, and neon lights. Her drawing is always kept.
- 🍿 A family build can carry Rootha's movies inside the APK (`SPELLCAR_APK_SHORTS`, see DEVELOPMENT.md). Never in
  public builds.
- ✈️ Plane adventure colors (Star Shop → App colors, free): a sky with drifting clouds and a little plane, airport-ticket game cards, a window-seat scene on Window Magic, and a boarding-pass reward card (`showCelebrate({ boarding: { name, from, to, gate, seat } })`). Light and dark; nothing in any game changes.
- 🐉 Window Magic dragon: Rootha wishes for two cards; fill the circles for both.
- 🐉 Count the Mana dragon: taking away. "You have 7. It costs 4. How many are left?"
- 🐉 Memory Match dragon: two cards match when their costs make 7.
- 🐉 Spell Echo dragon: copy the colors backwards and leave out the gold ones.
- 🐉 Spell Words dragon: spell four-letter words by ear while a dragon hides the picture.
- 🐉 Dragon level, above the rocket and earned by playing, with its own prizes. First up, Dragon Party: invite exactly
  three friends and use 8 or 9 mana.
- 🎙️ The tablet app has its own voice now, with no internet: nearly every line is a recording (Piper en_GB-cori-high)
  shipped inside the app. Names she makes up, AI stories and anything new still use the tablet's own voice.
- 🔵🔴 Faerie Pop rocket: each faerie now wears a thick ring and badge in her color, so blue and red are easy to tell apart.
- 🚀 Memory Match rocket: pair each card with its magic signs. Every cost on the board is different.
- 🔢 Count the Mana rocket level: "You have 2. It costs 5. How many more?" with her mana as filled circles and empty
  ones to tap and count.
- 🚀 Spell Echo rocket: copy the colors backwards, starting with two.
- 🚀 Magic Fog rocket: no fog, just a zoomed-in peek of the picture that slowly zooms out.
- 🌫️ Magic Fog: guessing while the fog is still thick earns two stars again (it always gave one), so the Fog Star
  treasure can be won.
- ⚔️ Who Wins? rocket level: two friends attack together. Add both powers (up to 10) and compare with the toughness.
- 💰 Treasure Catch rocket level: fill the chest with exactly the number asked, using coins worth 1, 2 or 3. Too many
  just starts a fresh chest, three chests finish the round, and there's no clock.
- 🚀 Window Magic rocket: Rootha wishes for one card; fill a circle for each mana it needs, then cast it. Her saved
  mana is left alone. Also: Window Magic now shows her saved mana when it opens (the counters read 0).
- 🚀 Rootha Says rocket: two moves in a row, in order.
- 🫧 Mana Bubbles rocket level: fill the circles in order by popping the color of the glowing one.
- 🧚 Faerie Pop rocket level: catch only the color Rootha calls, blue or red, and listen for the switch halfway.
- 🎈 New game, Dragon Party: invite creature friends until their costs use all your mana exactly. The number grows with
  the game's level.
- 🔤 New game Spell Words: see a picture, hear the word, tap letters to spell it (first reading).
- 🚀 Rocket level (age 6): mini games get a rocket button that switches on a harder way to play, game by game. Rocket wins
  earn prizes on the Star Map (planet stamp, Galaxy colors, a rocket for creatures, shooting-star stamp, a diploma).
- 💾 Restoring a backup now brings back her game levels too (they were saved but silently skipped).
- ✨ Rootha's pick sometimes picks Magic School (about one day in three, while there's a lesson left). Finishing a new
  lesson that day brings the two bonus stars. Once every lesson is done, the pick is always a game.
- 🎨 Rootha's pick sometimes picks Art Studio (about one day in four, once she has a creature): "Color one of your
  creatures!" Her first new painting that day brings the two bonus stars.

## 1.15.2 (2026-10-20)
- 💾 Backup now keeps her best scores in Spell Echo and Faerie Pop (and so her Echo Star and Faerie Star progress on the
  Star Map). Restoring keeps whichever score is higher.
- 🎨 Restoring a backup on a new tablet brings back the colors she picked (a theme she owns). It never changes colors
  already picked on that tablet. A new check makes sure every kind of saved data is in Backup and Restore.
- 📖 My Spellbook says hello now (it was the only quiet screen): "You have 3 stickers and 2 creatures. 4 more stars to
  your next sticker!" A new test checks that every screen speaks when she opens it.
- 🫧 Calmer with "reduce motion" on: the pulsing next lesson, the twinkling Star Map sky, the Star Shop's "Tap again!"
  button, Game Night's Next turn, "Painting with magic", and the treasure gem now hold still (they keep their gold glow).

## 1.15.1 (2026-10-19)
- 👆 Bigger taps: Count the Mana's circles, "Empty my mana", the Star Shop buttons, the speed pickers in Mana Bubbles and
  Rootha Says, Print my creatures, the ⭐ button, and the ✕ and 🌟 on her paintings are now at least 52px, like every other
  button she taps (the ✕ still looks small). A new test checks every screen.
- 📱 Small phones: on a 360px-wide phone the ⭐ button was pushed half off the right edge on every game screen. Now the
  game's name gets its own line under the buttons there, and a test checks every screen with big star numbers.
- 🌙 Dark mode: white words on the green, blue and red buttons were hard to read (Rootha Says' Start was 1.9:1). Those
  buttons now use deeper colors in both modes, and a test checks each one at 4.5:1 or better.
- 🎨 The "Level 6 · Rainbow Wizard" line on home is easier to read in every theme (it was faint in Candy and Forest).

## 1.15.0 (2026-10-19)
- 🎬 A gold "🎬 NEW" on My Spellbook (and on the movie) when Rootha has a movie she hasn't watched yet; it goes away once
  she watches it. Watched movies are kept in backups.
- For grown-ups: "How she's doing" now lists each mini game's level (1 to 5), so you can see which games have got trickier.
- ✨ Rootha's pick: each day one home tile wears a gold "✨ Rootha's pick" ribbon, chosen from the mini games she has
  played least, and home says which game it is. The first star she earns in it that day brings two bonus stars. It's
  a gentle suggestion, so there's no streak and nothing is lost if she plays something else.
- 🌀 Bonus lesson Practice Turn 5: Rootha's Big Turn, the turn after Dragon Day. Cast Prismari Command before combat
  (and zap Dad's flying Faerie), Rootha makes a 3/3 Elemental, the Dragon and the Elemental fly in together, and on
  Dad's turn Rootha, who stayed home, blocks Muddle. Works eyes-closed in listen mode too.
- Tests: the eyes-closed "every lesson page" smoke test runs again (it lost its `@test` on 2026-10-15), and
  `tools/check.py` now fails if any smoke test is missing `@test`.

## 1.14.0 (2026-10-17)
- 🎬 Rootha's movies: the family's own Rootha shorts (and one big movie of them all) at the top of My Spellbook. They come
  from the Spell Car server, download once, and then play offline in the car, with Rootha's voice at normal speed. Tap
  the heading to hear what they are. Nothing shows without a server, and the movies are never part of the app itself.
- Server: `GET /shorts` lists Rootha's shorts (private family movies kept only on the server, behind the app token)
  and `GET /shorts/<id>.mp4|.jpg` streams them, on both the Python server and the Worker.

## 1.13.2 (2026-10-17)
- ✨ A creature keeps its magic words when it's saved, so editing it to make a new AI picture still has her picks
  (and they're in backups).

## 1.13.1 (2026-10-17)
- 🎉 A level-up or sticker earned in the middle of Spell Echo or Rootha Says now waits until the game is over, so the
  celebration never covers the next color pattern or talks over Rootha.
- ↩️ A creature she made magic keeps her own drawing after it's saved, so editing it still offers "My drawing" (and it's
  in backups). An AI picture stays an AI picture when edited, instead of being offered as her drawing to repaint.

## 1.13.0 (2026-10-17)
- AI pictures: 12 magic words (pick up to 3) and 5 scenes shape the picture; still a fixed list, never free text.
- 🌟 Make my drawing magic: the AI repaints her own drawing in storybook style, with ↩️ to get hers back; 🌟 on Art Studio
  paintings makes a magic copy and keeps the original. New `/remix` endpoint in both servers with its own daily cap
  (`REMIXES_PER_DAY`, default 20); if the image model can't edit, the server turns repaint off and the app hides it.
- Game levels: every mini game levels 1 to 5 from the stars earned while playing it, with a medal, a celebration, and
  +3 stars. Spell Echo starts longer and plays faster, Faerie Pop speeds up, Magic Fog adds a 4th choice and slower fog.
- 🏆 Game trophies on the Star Map.
- Every game now gets trickier with its level: Memory Match 8 pairs and Count the Mana hides the running total (level 3),
  Mana Bubbles has fewer helpful bubbles, Rootha Says more tricks and a quicker pace, Treasure Catch faster treasure.
  Who Wins? adds a real-rules twist from level 3: Prismari Command hits the blocker for 2 first, and damage adds up.
- Magic movies default to Veo 3.1 Lite (about $0.40 per clip instead of $0.80); `VEO_MODEL` still switches back to Fast.
- Story prompt asks for simple, correct mana counting ("one blue mana, one red mana, that makes two mana").
- The nightly iterate prompt checks open GitHub issues before ROADMAP.md.
- Bonus lessons: Instant Magic (instants and flash on anyone's turn) and Practice Turn 4: Dragon Day (Treasure math,
  haste, why a creature spell doesn't trigger Rootha).
- Tests: `SMOKE_MODES=web` / `android` runs one half of the smoke suite; the movie test waits longer under load.

## 1.12.0 (2026-10-15)
- 🪣 The paint bucket bridges small gaps in her lines (up to about 10 px), so a nearly closed shape fills on its own
  instead of flooding the whole page, and the paint still reaches right up to the line. Big openings still let it through.
- 🔎 Sticker scene: tap a sticker on the picture to make it bigger (normal → bigger → biggest → back). Sizes are saved,
  printed, and backed up. (A tap instead of a pinch: easier for small hands.) Restored sticker ids are now checked too.
- 🖨️ Sticker scene → "Print my scene": her decorated picture (background, decorations, and stickers) as a landscape
  page to print and put on the fridge.
- 🏖️ Sticker scene: three new pictures to decorate, the Beach, Space, and Under the sea. Each keeps its own stickers
  (and they're in backups).
- ✨ New look for the home screen: every game has its own drawn badge instead of an emoji (a little Spell Car for
  Window Magic, a smiling cloud for Magic Fog, a treasure basket, a unicorn…). They're made by the app itself, so they
  look the same on every tablet, even older ones missing some emoji, and they pop in when she comes home. Tiles take a soft
  wash of their badge's color, the title is painted blue-to-red like her deck, Rootha's portrait has a rainbow ring, the
  game's badge shows next to its name at the top of each screen, and celebrations shine with slow golden rays.

## 1.11.0 (2026-10-15)
- **Security fixes:** restoring a crafted backup file could run script in the app (bad creature/painting ids or
  pictures). Please update from 1.10.0 or earlier.
- 🖍️ Art Studio → Coloring page now also offers her own drawn creatures (gold border): their crayon lines become
  coloring-page lines the 🪣 paint bucket stops at. Pictures too busy to color (most server-made ones) are left out.
  The paint bucket also fills right up under a line's soft edge now, so there's no pale seam.
- 🎬 Magic movies for paintings: with a Spell Car server, each Art Studio painting has a 🎬 button that makes it move
  (everything in it gently sways and twinkles). Painting movies join Movie night, and removing a painting removes its
  movie too. Repainting makes a fresh movie. (Continues from luna-spell-car-archive #29.)
- Security: a crafted backup file can no longer inject markup through creature or painting ids. Restore keeps only
  plain ids, and the painting gallery builds its buttons without HTML strings.
- Security: pictures in a backup must be complete base64 JPEG/PNG data URLs (the old check only looked at the start),
  and creature and painting pictures are checked again before they're shown.
- 🐎 The Pegasus joins the Star Shop creatures (15 stars): a running horse with a white feathered wing drawn on its
  picture (there's no pegasus emoji on older tablets), and its accessory sits on its head. The Spell Car server can
  draw and animate it too.

## 1.10.0 (2026-10-15)
- 📊 For grown-ups → "How she's doing": her favorite games, Count the Mana and Who Wins first-try accuracy, lessons
  finished, and stars earned. Counted on the device only (part of progress stats, so it's in backups); never sent anywhere.
- Easier-to-read buttons: white text on filled buttons now has at least 4.5:1 contrast in every theme, in light and
  dark mode (dark mode and the Ocean, Candy, Forest, and Rainbow themes were too pale). A test and a static check keep it that way.
- 🍿 Movie night: My Spellbook → "🎬 Movie night" plays every magic movie she has (cards she's cast and her creatures)
  back to back, says each name, and ends with "The end!". Big Next and Stop buttons; a clip that can't play is skipped.
- 🏰 Make a Creature: "Where does it live?" puts the magic picture in a castle, on a beach, in space, or in a meadow
  (or the original sparkles). Older creatures look exactly the same, and their movie clips still match.
- 🧜‍♀️ The Mermaid joins the Star Shop creatures (15 stars). The Spell Car server can draw and animate her.
- Going public as free fan content: the Wizards Fan Content Policy notice is in For grown-ups and the README, the
  README is rewritten for the public (install from Releases, screenshots, offline by default, credits and licenses),
  Fredoka's OFL license now ships with the font, and public files no longer mention the kids' ages or names.

## 1.9.0 (2026-10-15)
- **Fixes:** leaving Treasure Catch mid-round could hide Start when she came back (in 1.8.0). Please update from 1.8.0.
- 🌷 Three new secrets (nine in all): wake Faerie Pop's sleepy owl, catch three gems in one Treasure Catch round, and
  finish a lesson with your eyes closed. Finding every secret opens the hidden **Secret Garden** colors (pink and
  green, with drifting petals) in the Star Shop. Secrets found mid-game celebrate after the round, not over it.
- Seasonal and garden decorations now float behind the app instead of over the game tiles.
- 🗓️ Weekly challenge: a different goal each week (catch 20 faeries, cast 5 spells, win Memory Match twice, …) shown on
  home and read aloud when tapped. Finishing earns a special sticker (its own row in My Spellbook) and +5 stars.
  Missing a week costs nothing. Progress and challenge stickers are in backups.
- New static check: released CHANGELOG sections must match what the last tag shipped (the `merge=union` rule can
  slide an Unreleased line into a release during a rebase; this catches it).
- 🌞 Daily hello: the first time she opens Spell Car each day, Rootha says good morning, afternoon, or evening with a
  little gift (+2 stars). No streaks, nothing to lose by skipping a day.
- 🖍️ Coloring pages in Art Studio: six line drawings to color (heart, star, flower, rainbow, castle, butterfly). The new
  🪣 paint bucket fills a space with one tap and stops at the lines (it also works on her own paintings). Finished pages
  save to her gallery with the lines on top.

## 1.8.0 (2026-10-15)
- 💰 New mini game, **Treasure Catch**: Goldspan Dragon flies across the night sky dropping coins (+1) and gems (+3);
  slide the big basket to catch them. 30-second rounds, nothing to lose, stars like Faerie Pop, and a best score
  (kept in progress stats, so it's in backups).
- "NEW" tags on small home tiles now look like the wide ones (gold pill).
- 🛡️ Magic School bonus lesson: **Practice Turn 3**, Dad's turn: pick the best blocker, only flyers block flyers,
  sometimes it's smarter to take a little damage, and a double block.
- 🎧 Eyes-closed mode now plays every lesson whole: putting a turn in order, paying with lands, and finding the parts of
  a card become spoken two-choice questions ("Where is the mana cost on a card? Tap blue for in the top corner…").
- 📶 Cloud voice works offline for phrases she's heard: neural-voice clips are kept on the tablet (newest 400) and
  played from there first, so lessons and games keep their voice when the car loses signal. New phrases still fall
  back to the tablet voice. The cache is re-fetchable, so it isn't part of backups.
- 🏠 Home in landscape shows three games per row; an odd game out spans its whole row instead of sitting alone.
- 🎧 Eyes-closed car mode in Magic School: "Listen with eyes closed" plays any lesson as voice only. Pages turn by
  themselves, and she answers by tapping the big blue half or red half of the screen ("Tap blue for Library. Tap red
  for Graveyard."). Finishing one earns a star.
- 🐲 Magic School bonus lesson: **Practice Turn 2**, a harder guided turn: pay for Goldspan Dragon, haste, Treasure,
  flyers blocking flyers, who's defeated, blocked attackers don't hit the player, tapped creatures can't block, and
  Treasure worth two with Goldspan out. It glows once the twelve are done and never hides the diploma.
- 🖼️ Sticker scene: My Spellbook → "My sticker scene". Drag (or tap) her earned stickers onto a castle, sky, or meadow
  picture, drag them around, or drag one off to take it away. Each picture keeps its own stickers, and they're in Backup.
- ✨ Little polish: "NEW" on a home tile goes away once she's opened that game (saved and in backups); Memory Match
  gives a soft sound on a miss and says "Try again!" the first two times; an empty Art Studio says where paintings
  will live; Spell Echo no longer shows its name twice.
- 📏 Bigger games on the tablet: Spell Echo pads, Faerie Pop pools, Rootha's face, and Mana Bubbles (field and bubbles)
  grow to fill the screen, and in landscape everything (Start included) still fits without scrolling. Phones unchanged.
- ❤️ Game Night turn helper, easier without reading: the six turn steps are big picture buttons (🔄 🃏 ⛰️ ✨ ⚔️ ✅);
  tap one to hear it again. The "whose turn" banner wears that player's colour, "Next turn" glows on Done, and with
  "Face each other" the banner turns around to face whoever is playing.
- 💬 Questions are now a big, spoken pop-up with picture buttons (Remove a creature or painting, Start over, New game)
  instead of browser dialogs Luna couldn't read. Back or tapping outside just closes the question.
- 🎨 Art is never lost by accident: ✖ or the tablet's Back button while painting asks "Keep your painting?" (empty pages
  still close straight away).
- New static check: no browser dialogs in the games (the grown-up "make all movies" button keeps its one on purpose).
  Smoke tests fail on any browser dialog; `SMOKE_ONLY=name,name` runs a few tests while developing.
- `tools/live_check.py`: checks a deployed server end to end (story, picture, voice, optional one Veo clip), never prints secrets.
- `SPELLCAR_URL` + `SPELLCAR_APP_TOKEN` at build time preconnect the tablet APK to the server (no Azure/Google keys in the app).
- `AGENT_HANDOFF.md`: step-by-step deploy instructions for a home agent.
- Tests: fixed a 1-in-20 flake (a natural 20 in Game Night opened a celebration that blocked the next test).

## 1.7.0 (2026-10-15)
- 🎓 Magic School: the printed Spellbook as twelve spoken, tappable lessons: colors, zones, parts of a card
  (tap the real card), kinds of cards, tapping lands to pay costs, putting a turn in order, combat with flying and
  haste, prowess and magecraft, Treasure, Rootha's Elemental trick, how to win, and a full guided Practice Turn.
  Finishing all twelve unlocks a printable Magic School diploma (PDF).
- 🌌 Star Map: twelve harder hidden treasures (Spell Echo 8 in a row, 25 faeries, cast every card, 10-answer
  streaks, a mistake-free Practice Turn, and more) light up Galazeth's constellation, with a glowing reveal and
  progress for each. Finding all twelve unlocks a secret Starlight theme.
- Progress stats (streaks, casts, creatures, paintings, lessons) are tracked and included in backups (v4).
- New static check: state classes that reuse a component's name (the cause of the blank lesson tile).
- Spell Car server for Cloudflare Workers (`worker/`): KV for caps and jobs, R2 for movie clips, a cron trigger that
  finishes clips in the background, and `./deploy.sh` (KV/R2 auto-created, secrets uploaded from `worker/.secrets`).
  The same server tests and app smoke tests pass against it.

## 1.6.0 (2026-10-15)
- Three new mini games: 🎵 Spell Echo (copy the color-and-sound pattern; gets longer and faster), 🧚 Faerie Pop
  (30-second catch-the-faeries, unicorns worth 3, don't wake the owl), 🌫️ Magic Fog (guess who's hiding as the fog clears).
- Levels: ten wizard ranks from Apprentice to Planeswalker, earned from lifetime stars, with a level-up celebration and
  +5 bonus stars. Level shown in the top bar and on the home screen.
- ⭐ Star Shop (tap the star counter): 6 new creatures, 6 accessories, 4 app color themes, and 3 Art Studio brushes
  (gold glitter, unicorn stamp, star stamp). Two taps to buy. Spending never lowers levels or stickers.
- 🔮 Six hidden secrets (+5 stars each) with hints in My Spellbook; seasonal decorations (Halloween week, December).
- Backup v3 carries levels, purchases, secrets, and theme. Server accepts the new creatures and accessories.
- Fixes: Faerie Pop style clash; "No creatures yet" wrapping. New static check catches CSS class clashes.

## 1.5.0 (2026-10-14)
- 🎬 Magic movies with Google Veo: tap a card in My Spellbook (or 🎬 on a creature) → Make it move. Clips play
  in the cast celebration, stretch 8 s → 10 s, keep a sound toggle, and are stored on the device for offline play.
  Grown-ups can make all 14 deck cards move at once. Clips are shared across devices without paying twice.
- Spell Car server: `/animate` + background Veo poller, disk cache, `VIDEOS_PER_DAY` cap, Docker volume for clips.
- Tests: fake Veo (long-running operations + a real WebM clip), 11 new server tests, end-to-end movie smoke test.

## 1.4.0 (2026-10-14)
- Mana Bubbles: 🐢 Slow / 🐇 Normal / ⚡ Fast speed, remembered; switching restarts the bubbles at the new speed.
- Game Night: turn helper. "Next turn" passes to the next player who's still in, highlights their panel, and reads the turn steps (Untap, Draw, Land, Cast spells, Attack!, Done); "Who goes first?" starts the first turn.
- Quiet car mode in For grown-ups: voice only, no chimes.
- Nightly iteration setup: CLAUDE.md, routine prompt, cloud setup script, FEEDBACK.md inbox.

## 1.3.0 (2026-10-14)
- Spell Car server (`server/`): self-hosted, stdlib-only bridge to Azure OpenAI and Azure AI Speech. Keys stay on the server; endpoints accept only structured input; daily caps; Docker Compose.
- Tablet app: Story Time via the server, 🪄 AI picture in Make a Creature, neural cloud voices (Ana, Jenny, Aria, Ava, Emma, Guy) for stories or everything, with automatic fallback to the tablet voice.
- Android: INTERNET permission (used only for the optional server).
- Tests: fake Azure stack, 15 server tests, cloud smoke tests through the Android build.
- `make dev` prints the computer's real LAN address for opening on the tablet.

## 1.2.0 (2026-10-14)
- Art Studio: free painting with a saved gallery (tap a painting to keep working on it); paintings are included in backups.
- Development cycle: VERSION file, `make dev` live-reload server, `make test` (static checks + Playwright smoke tests for web and Android builds), `make release`, `make install`, CI workflow.
- Version number shown in the For grown-ups panel.

## 1.1.0 (2026-10-14)
- Mana Bubbles, Game Night (life counter + dice), draw-your-own creature art, backup & restore, Android file picker.
- Fix: Story Time character picker wraps instead of scrolling sideways.

## 1.0.0 (2026-10-14)
- First Android build: native TTS bridge, voice settings, offline assets, printable creature cards.
- Games: Window Magic, Make a Creature, Story Time (web), Memory Match, Count the Mana, Who Wins?, Rootha Says, My Spellbook.
