/* Every line Luna's Spell Car can speak, built from the app's own tables. Evaluated inside the running app by
   tools/voice_lines.py (Playwright) and by tests/smoke.py, so a new card, lesson or shop item is picked up by itself.
   Returns whole lines; the pack stores them sentence by sentence (see voice_lines.py).
   Plain strings passed to say() are found by voice_lines.py in the source; this file covers lines with a value in them.
   Left out on purpose (the device voice speaks them): names she types or that Make a Creature invents (in stories too), AI stories, and
   the "N more stars for level L" lines above level 2. */
(() => {
  const L = new Set(), add = (...a) => a.forEach(t => t && L.add(t));
  const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
  const num = n => numWords[n] || n;
  const says = CARDS.map(c => c.say), games = Object.values(GAME_NAMES), fighters = CARDS.filter(c => c.p !== null);
  const colorWords = (u, r, any, sep) => [u && `${u} blue`, r && `${r} red`, any && `${any} of any color`].filter(Boolean).join(sep);

  // home, stars, stickers, levels, treasures, secrets, challenges
  ["window", "bubbles", "memory", "count", "battle", "says", "echo", "pop", "fog", "catch"].forEach(g => add(` For a big challenge, tap the rocket!`));
  PICKS.forEach(p => add(`Pick a magic game! Rootha's pick for today is ${pickName(p)}.`));
  add("Pick a magic game! Color one of your creatures!");
  PICKS.forEach(p => ["learned in", "painted in", "played"].forEach(did => {
    if (({ school: "learned in", studio: "painted in" }[p] || "played") === did) add(`You ${did} Rootha's pick, ${pickName(p)}! Two bonus stars!`); }));
  ["morning", "afternoon", "evening"].forEach(p => add(`Good ${p}, Luna! Rootha has a little gift for you. Two stars!`));
  LEVELS.forEach(l => add(`Level up! You're a ${l[1]} now! Here are five bonus stars!`));
  range(1, 60).forEach(n => add(`Wow! ${n * 10} stars! You earned a new sticker!`));
  range(1, 60).forEach(n => { const s = `${n} sticker${n > 1 ? "s" : ""}`; add(`My Spellbook! You have ${s}.`);
    if (n <= 40) range(1, 8).forEach(k => add(`You have ${s} and ${k} creature${k > 1 ? "s" : ""}.`)); });
  add("Here are your stickers."); range(1, 8).forEach(k => add(`Here are your stickers and ${k} creature${k > 1 ? "s" : ""}.`));
  range(1, 10).forEach(n => add(`${n} more star${n > 1 ? "s" : ""} to your next sticker!`));
  ROCKET_LADDER.forEach(r => { add(`${r.name}! ${r.where}`, `${r.name}! It's yours!`); range(1, r.at).forEach(n => add(`${r.name}. Win ${n} more with the rocket on!`)); });
  games.forEach(g => { [2, 3, 4].forEach(l => add(`${g} level ${l}! It gets a little trickier now. Three bonus stars!`));
    add(`${g} level five! You won the golden trophy!`, `${g} is level five. Golden trophy!`); [1, 2, 3, 4].forEach(l => add(`${g} is level ${l}.`));
    range(1, GAME_LV[1]).forEach(n => add(`Earn ${n} more stars in ${g} for level 2!`)); });
  TREASURES.forEach(t => add(`The ${t.name}! You found it!`, `This star is still hiding. ${t.hint}`, `Here's a clue. ${t.hint}`,
    `A treasure! You found the ${t.name}! Look, a new star is shining in the sky!`,
    `You found the ${t.name}! And that's every star! Galazeth's constellation is complete! You unlocked the Starlight colors!`));
  EGGS.forEach(e => add(`${e.name}! You found it!`, `Here's a hint. ${e.hint}`, `You found a secret! ${e.name}! Five bonus stars!`));
  CHALLENGES.forEach(c => { add(`This week's challenge: ${c.text}.`, `You did it! ${c.text}! You earned a special sticker, and five stars!`);
    range(0, c.goal).forEach(n => add(`You have ${n} so far!`)); });

  // Star Shop
  range(0, 300).forEach(n => add(`Star Shop! You have ${n} stars to spend.`));
  SHOP.forEach(it => {
    const where = it.id.startsWith("kind:") || it.id.startsWith("acc:") ? "Find it in Make a Creature!" : it.id.startsWith("brush:") ? "Find it in Art Studio!" : "Look at the new colors!";
    add(`You already have the ${it.name}!`, `${it.name} colors!`);
    if (it.price && it.price < 999){
      add(`The ${it.name} is in the Star Shop for ${it.price} stars!`, `The ${it.name} costs ${it.price} stars. Tap again to buy it!`, `Yay! You got the ${it.name}! ${where}`);
      range(1, it.price).forEach(n => add(`You need ${n} more. Play games to earn stars!`)); }
  });

  // Window Magic (normal and rocket) and Mana Bubbles: every state each card's cost allows
  CARDS.forEach(c => {
    const T = total(c); add(`Sparkle sparkle! You cast ${c.say}!`, `Sparkle! You cast ${c.say}!`, `${T}! Exactly right! Now tap the card to cast it!`);
    for (let U = 0; U <= c.u; U++) for (let R = 0; R <= c.r; R++){ const need = [U && `${U} more blue`, R && `${R} more red`].filter(Boolean); if (need.length) add(`${c.say} needs ${need.join(" and ")}.`); }
    range(1, Math.max(1, T)).forEach(n => add(`${c.say} needs ${n} more mana of any color.`));
    for (let U = 0; U <= T; U++) for (let R = 0; R <= T - U; R++){
      if (Math.max(U, c.u) + Math.max(R, c.r) > T) continue;
      const u = Math.max(0, c.u - U), r = Math.max(0, c.r - R), w = colorWords(u, r, T - U - R - u - r, " and "); if (!w) continue;
      add(`${U + R}! It needs ${w} more.`, `That's too much. Try again! It still needs ${w}.`, `${c.say} needs ${w}.`);
      if (!U && !R) add(`Rootha wishes for ${c.say}. It needs ${w}.`, `Next, Rootha wishes for ${c.say}.`);
    }
    add(`Pop pop pop! You cast ${c.say}!`, `Pop bubbles to cast ${c.say}!`, `Rocket! Cast ${c.say}. Fill the circles in order. Pop the color of the glowing circle.`);
    for (let u = 0; u <= c.u; u++) for (let r = 0; r <= c.r; r++) for (let n = 0; n <= c.g; n++){ const w = colorWords(u, r, n, ", and "); if (w) add(`You need ${w}.`); }
  });
  ["blue", "red", "any color"].forEach(w => add(`First, ${w}!`, `Now ${w}!`, `Pop ${w}.`));
  add("Purple! That's blue and red together! A new card is glowing!", "Tap the colors until every circle is full. Then tap the card!");
  ["blue", "red"].forEach(k => { add(`No more ${k}!`); range(1, 14).forEach(n => add(`${n} ${k}! A new card is glowing!`)); });

  // Make a Creature, painting, Spellbook
  KINDS.forEach(k => add(`${k.name}!`, `Draw your ${k.name.toLowerCase()}! Tap the ghost if you want a guide to trace.`));
  Object.values(COLORS).forEach(c => add(`${c.name}!`));
  POWERS.forEach(p => add(`${p.label}! ${p.text.replace(/\(.*\)/, "")}`));
  ACCS.forEach(a => add(`${a.label}!`)); MAGIC_WORDS.forEach(w => add(`${w[2]}!`, `No more ${w[2].toLowerCase()}.`));
  BGS.forEach(b => add(`It lives in the ${b.label.toLowerCase()}!`, `In the ${b.label.toLowerCase()}!`));
  range(0, 9).forEach(v => add(`Power ${v}.`, `Toughness ${v}.`)); range(1, 9).forEach(v => add(`It costs ${v}.`));
  ["painting", "drawing"].forEach(w => add(`Do you want to keep your ${w}?`));
  ["Gold glitter", "Unicorn stamp", "Star stamp", "Planet stamp", "Shooting star stamp"].forEach(t => add(`${t}!`));
  COLOR_PAGES.forEach(p => add(`Color ${p.call || "the " + p.name}! Tap a space with the paint bucket, or use a crayon.`));
  range(1, 12).forEach(n => add(`Restored! ${n} creature${n > 1 ? "s" : ""} came home.`));

  // Count the Mana, Dragon Party
  range(1, 10).forEach(n => { add(`${num(n)}!`, `${num(n)} any color!`, `That makes ${n}!`, `It costs ${n}.`, `You have ${n}.`);
    range(1, 9).forEach(m => { if (n + m <= 10) add(`Yes! ${num(n)} and ${num(m)} more makes ${num(n + m)}!`); }); });
  CARDS.forEach(c => {
    const parts = [c.g && `${c.g} of any color`, c.u && `${c.u} blue`, c.r && `${c.r} red`].filter(Boolean);
    add(`${c.say}. How many mana in all? Tap the circles to count!`, `How many mana does ${c.say} cost?`, `Yes! ${parts.join(", plus ")}.`);
    add(`Rocket! ${c.say}. How many more do you need? Tap the empty circles to count.`);
    range(0, 9).forEach(n => { if (c.p !== null && n < total(c)) add(`That's too much mana! ${c.say} costs ${total(c)}, and you have ${n} left. Try another friend, or tap a friend again to send them home.`); });
    add(`${c.say} is coming!`);
  });
  range(1, 9).forEach(n => add(`${n} mana left.`, `Bye for now! ${n} mana left.`));
  range(5, 9).forEach(n => add(`Dragon party! You have ${n} mana. Invite friends until it's all used! Tap a friend to invite them.`, `Hooray! You used all ${n} mana. It's a dragon party!`));

  // Who Wins?
  fighters.forEach(d => {
    add(`${d.say} has ${d.t} toughness. Is ${d.say} defeated?`, `First, Prismari Command deals 2 damage to ${d.say}.`, `${d.say} is defeated!`, `${d.say} is safe!`);
    if (d.p > 0) add(`${d.say} attacks with ${d.p} power!`, `Then ${d.say} attacks with ${d.p} power!`, `Damage adds up!`, `Two plus ${d.p} is ${d.p + 2}.`);
    fighters.forEach(b => { if (b !== d && b.p > 0 && d.p > 0 && b.p + d.p <= 10) add(`Rocket! ${d.say} has ${d.p} power, and ${b.say} has ${b.p} power.`, `${d.p} plus ${b.p} is ${d.p + b.p}.`); });
  });
  add("They attack together, so add them up! Tap the left button for yes, or the right button for no.");
  range(1, 11).forEach(n => add(`Yes! ${n} damage is enough.`, `Right! ${n} damage is not enough.`));

  // Rootha Says, Spell Words, Memory, Spell Echo, Faerie Pop, Magic Fog, Treasure Catch, movies
  MOVES.forEach(m => { add(m[2], `Rootha says, ${m[1]}!`); MOVES.forEach(n => { if (n !== m) add(`Rootha says, first ${m[1]}, then ${n[1]}!`, `First ${m[1]}, then ${n[1]}!`); }); });
  Object.keys(WORDS3).concat(Object.keys(WORDS4)).forEach(w => { const sp = [...w].map(letterSay).join(", ");
    add(`Spell ${w}. Tap ${sp}.`, `${sp}. ${w}! You spelled ${w}!`); [...w].forEach(c => add(letterSay(c))); });
  add("Spell Words! Tap the letters.");
  says.forEach(s => { add(`${s}! A match!`, `It's ${s}! Super fast! Two stars!`, `${s}!`, `Want to see ${s} move? Tap make it move!`, `${s} can move now! Tap the picture to watch.`,
    `The magic movie for ${s} didn't work this time. We can try again later.`, `Rootha is making a magic movie of ${s}! It takes a few minutes. You can keep playing.`); });
  says.concat("your painting", "your card", "your creature").forEach(s => add(`${s.charAt(0).toUpperCase() + s.slice(1)} is moving! Rootha's magic!`,
    `Rootha's magic is ready for ${s}! Open the picture and tap make it move.`, `${s} can move now! Tap the picture to watch.`, `Want to see ${s} move? Tap make it move!`,
    `Rootha is making a magic movie of ${s}! It takes a few minutes. You can keep playing.`));
  add("Rootha's big movie!", "You can cast it in Window Magic!");
  CARDS.forEach(c => add(`${total(c)} mana for ${c.say}!`));
  range(4, 30).forEach(n => add(`You found them all in ${n} tries! Two stars for you!`));
  Object.values(ECHO_NAME).forEach(c => add(c));
  range(0, 25).forEach(r => add(`Great game! You remembered ${r} colors in a row!`, `A new record! You remembered ${r} colors!`)); range(1, 5).forEach(k => add(`Wow! ${k * 5} in a row!`));
  ["Yes!", "Perfect!", "Great memory!", "Sparkly!", "You got it!", "A gem!", "Sparkly gem!", "Three treasures!", "That's right!"].forEach(t => add(t));
  ["blue", "red"].forEach(c => add(`Catch only the ${c} faeries!`, `Try again! Catch ${c}.`, `Switch! Now catch only the ${c} faeries!`, `Rocket! Catch only the ${c} faeries!`));
  range(0, 60).forEach(n => add(`Time's up! You caught ${n}! That's a new record!`, `You caught ${n} treasure${n === 1 ? "" : "s"}!`));
  range(1, 10).forEach(n => add(`${n}!`)); range(4, 10).forEach(n => add(`Too many! Here's a fresh chest. We need exactly ${n}.`, `Chest full! Now fill the next one with exactly ${n}.`, `Rocket! Fill the chest with exactly ${n}. Count the coins!`));

  // Magic School: pages, questions with the answers in any order, and eyes-closed mode (listenPages is random only in "pay")
  const perms = a => a.length < 2 ? [a] : a.flatMap((x, i) => perms([...a.slice(0, i), ...a.slice(i + 1)]).map(p => [x, ...p]));
  LESSONS.forEach(l => {
    add(`You finished ${l.title}! Three stars for you!`, `You finished ${l.title}! Great practice!`, `Great listening! You did ${l.title} with your ears! One star for you!`);
    l.pages.forEach(pg => {
      if (pg.text) add(plain(pg.text)); if (pg.why) add(pg.why); if (pg.q) add(pg.q);
      if (pg.t === "quiz"){ perms(pg.opts.map(o => o.l)).forEach(p => add(`${pg.q} ${p.join(", or ")}?`)); pg.opts.forEach(o => add(`Not ${o.l}. Try again!`)); }
      if (pg.t === "hot") pg.spots.forEach(s => { add(`Tap ${s.l}!`, `Yes! Now tap ${s.l}.`, `That's ${s.l}.`, `Find ${s.l}!`); });
      if (pg.t === "order") pg.items.forEach(it => add(`${it[1]}! What's next?`));
      if (pg.t === "pay") add(`You paid the mana and cast ${CB(pg.card).say}!`);
      const real = Math.random; [0.1, 0.9].forEach(v => { let lp; Math.random = () => v; try { lp = listenPages(pg); } finally { Math.random = real; }
        lp.forEach(q => { if (q.why) add(q.why); if (q.q) add(plain(q.q)); (q.opts || []).forEach(o => add(`Tap blue for ${o.l}.`, `Tap red for ${o.l}.`, `Not ${o.l}. Listen again.`)); }); });
    });
  });

  // Game Night (the names it starts with), scenes, bubbles speed, brushes
  ["Luna", "Dad", "Player 1", "Player 2", "Player 3", "Player 4"].forEach(n => { add(`${n}'s turn!`, `${n} goes first!`, `Oh no! ${n} is out of life!`); range(0, 45).forEach(v => add(`${n}, ${v}.`)); });
  NT_STEPS.forEach(s => add(s[1])); [20, 40].forEach(n => add(`Let's play! Everyone starts with ${n} life.`)); range(1, 20).forEach(n => add(`You rolled ${n}!`));
  Object.values(SCENES).forEach(s => add(s.say)); Object.values(BUB_SPEEDS).forEach(s => add(s.say)); PLACES.forEach(p => add(`${p.label}!`));
  CARDS.forEach(c => add(c.name)); ["Crayon!", "Rainbow!", "Sparkles!", "Hearts!", "Eraser!", "Paint bucket! Tap a space to fill it with color.", "Remove this painting?"].forEach(t => add(t));

  // Built-in stories (web/pack.json) about the card friends, in every place, with every pair of mana numbers; read aloud piece by piece
  const friends = CARDS.filter(c => STAR_DESC[c.name]).map(c => c.name), real = Math.random;
  try {
    PACK.stories.forEach(s => PLACES.forEach(p => friends.forEach(a => friends.forEach(b => { if (a === b) return;
      const sums = a === friends[0] && b === friends[1] ? range(0, 24) : [0];  // the numbers never share a sentence with a name
      sums.forEach(k => { const draws = [k % 5, Math.floor(k / 5)]; Math.random = () => (draws.shift() + .5) / 5;
        const t = tellStory(s, p.id, [a, b]); add(t.title); t.body.split(/\n+/).forEach(par => add(...splitSentences(par))); }); }))));
  } finally { Math.random = real; }

  // Sky Trip: lists and sums are recorded in pieces ("cloud," "2 birds," "and 3 more."), since any order can come up
  SKY_THINGS.forEach(([, w]) => add(`${w},`, `${w}.`, `Not ${w}.`)); SORTS.forEach(([kind, xs]) => { add(`The others are each ${kind}.`); xs.forEach(([, w]) => add(`Not ${w}.`)); });
  ["birds", "balloons", "stars", "butterflies"].forEach(w => range(2, 11).forEach(n => add(`${n} ${w},`)));
  range(1, 11).forEach(n => add(`and ${n} more.`)); range(1, 5).forEach(n => add(`Then ${n} fly away.`)); range(0, 24).forEach(n => add(`Not ${n}.`));
  add("What comes next?", "And then?", "How many altogether?", "How many are left?", "Which one doesn't belong with the others?", "Which cloud has the most gold dots?", "Which cloud has the fewest gold dots?",
    "Look carefully!", "Tap ready, and one will hide.", "Whoosh! Which one is hiding?", "Try again!", "Yes! You found a present.", "All your sky friends cheer for you!", "Where shall we fly next?",
    "You found the secret moon!", "The Night Flight! Shhh, the stars are out, and the puzzles are trickier.", "Welcome aboard, Captain Luna! Let's visit six clouds.",
    "Here is your boarding pass, Captain Luna!", "Off to the moon!", "Off to the clouds!", "Happy landing, Captain Luna! Here is your postcard! Your postcard is in Art Studio. And look, is that a moon up there?");
  PACK.riddles.forEach(x => { add(x.q); [x.a, ...x.w].forEach(([, w]) => add(`Not ${w}.`)); });
  PACK.friends.forEach(f => add(`${f.name}!`, `It's ${f.name}!`, `${f.name} came along, too!`, `${f.name} wants to fly with you!`));
  SKY_PRIZES.forEach(p => add(`${p.at} sky friends! You won the ${p.name}! ${p.where}`));
  STYLES.forEach(([n]) => add(`Ta-da! ${n}! Tap again for another kind of magic, or tap My drawing to see yours.`, `Ta-da! ${n}! And your first painting is still there too.`));
  add("Your painting is magic!");
  // 🐉 Dragon level, game by game. Long rows ("first ..., then ..., then ...") are recorded in pieces, like Sky Trip's lists.
  const bits = t => t.split(/(?<=[.!?]) /).flatMap(s => s.split(/(?<=,) /)), pairs = (xs, f) => xs.forEach(a => xs.forEach(b => { if (a !== b) f(a, b); }));
  const dragon = {}, dg = (g, ...a) => a.forEach(t => (dragon[g] = dragon[g] || new Set()).add(t));
  ["window", "count", "party", "battle", "says", "words", "memory", "echo", "pop", "fog", "catch", "bubbles"].forEach(g => dg(g, "Dragon level!", "For the Dragon level, tap the dragon!"));
  pairs(CARDS.filter(c => total(c) >= 1), (a, b) => {  // two wishes, 9 mana at most
    const u = a.u + b.u, r = a.r + b.r, T = total(a) + total(b); if (T > 9) return;
    dg("window", `Rootha wishes for ${a.say} and ${b.say}.`, "Next,", `Sparkle! You cast ${a.say} and ${b.say}!`, "Fill every circle, then tap a card!", `${T}! Exactly right! Now tap the card to cast it!`, "All full! Now tap the card to cast it.");
    for (let U = 0; U <= T; U++) for (let R = 0; R <= T - U; R++){
      if (Math.max(U, u) + Math.max(R, r) > T) continue;
      const nu = Math.max(0, u - U), nr = Math.max(0, r - R), w = colorWords(nu, nr, T - U - R - nu - nr, " and "); if (!w) continue;
      dg("window", `Together they need ${w}.`, `That's too much. Try again! It still needs ${w}.`); if (U + R) dg("window", `${U + R}! It needs ${w} more.`);
    }
  });
  CARDS.map(c => [c, total(c)]).filter(([, t]) => t >= 2 && t <= 8).forEach(([c, t]) => range(t + 1, 9).forEach(n => dg("count", `You have ${n} mana. ${c.say} costs ${t}. How many are left? Tap ${t} circles to spend them, then count the rest.`,
    `Spend ${num(t)}!`, `Yes! ${num(n)} take away ${num(t)} leaves ${num(n - t)}!`)));
  range(1, 9).forEach(n => dg("count", `Spend ${num(n)}!`, `${num(n)}!`)); dg("count", "Hmm, try again! Spend them, then count what is left.");
  [8, 9].forEach(n => dg("party", `You have ${n} mana. Invite exactly three friends, and use it all!`, `Hooray! You used all ${n} mana. It's a dragon party!`));
  range(1, 8).forEach(n => dg("party", `Three friends, but ${n} mana left. Tap a friend and try another.`));
  dg("party", "Only three friends fit! Tap a friend to send them home.", "All the mana is used, but the party needs three friends. Tap a friend to send them home.");
  pairs(fighters, (a, d) => { if (a.p > 0 && d.t - a.p >= 2) dg("battle", `${a.say} has ${a.p} power, but ${d.say} has ${d.t} toughness. One friend is not enough! Tap the helper who makes enough.`);
    if (a.p > 0 && d.p > 0) dg("battle", `Yes! ${a.p} plus ${d.p} is ${a.p + d.p}. That's enough.`); if (d.t > 2) dg("battle", `${d.say} is defeated!`); });
  dg("battle", "Try again! Count both friends' red dots, then compare them with the purple dots.");
  dg("says", "Three moves in a row! Do them in order, but only if Rootha says. Tap start.", "Here we go!", "Gotcha! Rootha didn't say it! Did you move?", "Rootha says, great job!");
  MOVES.forEach(m => ["first X, then X, then X!", "First X, then X, then X!"].forEach((s, i) => dg("says", ...bits((i ? "" : "Rootha says, ") + s.replaceAll("X", m[1])))));
  Object.keys(WORDS4).forEach(w => { const sp = [...w].map(letterSay); dg("words", "The dragon is hiding the picture. Listen.", `Spell ${w}. Tap the letters.`, `${sp.join(", ")}. ${w}! You spelled ${w}!`, ...sp); });
  dg("words", "Try again! Look, a little hint.", "Try again!");
  [[2, 5], [5, 2], [3, 4], [4, 3]].forEach(([a, b]) => dg("memory", `${a} and ${b} make seven! A match!`));
  dg("memory", "Find two friends whose magic makes seven. Count their circles!", "Not a match. Try again!", "Not those two. Try again!");
  dg("echo", "Watch the colors, then tap them backwards, but skip the gold ones! Tap start!", "Backwards, and skip the gold!", "Now backwards!", "Oops! Try again. Watch, then go backwards.");
  ["blue", "red", "purple"].forEach(c => dg("pop", `Catch the faeries, but not ${c}!`, `Switch! Now catch the faeries, but not ${c}!`, `Try again! Not ${c}.`));
  dg("pop", "Purple faeries are here too. I will say one color to leave alone. Catch the other two. Tap start!");
  dg("fog", "This tiny piece is upside down. Turn it around in your head, and tap the picture it comes from!", "Not that one! Look closer.", ...says.map(s => `It's ${s}! You found it!`));
  dg("catch", "Every chest holds ten, and some treasure is inside already. Catch coins to make ten. Tap start!", "Ten! Chest full!", "You filled three chests with exactly the right treasure! Hooray!");
  range(2, 7).forEach(n => dg("catch", `Make ten! The chest already has ${n}.`, `Ten! Chest full! The next one already has ${n}.`, `That's more than ten. The chest goes back to ${n}. Try again!`));
  CARDS.forEach(c => dg("bubbles", `Cast ${c.say}.`, `Pop pop pop! You cast ${c.say}!`)); dg("bubbles", "Remember the colors, then they hide.", "Try again! Tap the circles to peek.");
  ["blue", "red", "any color"].forEach(w => dg("bubbles", `First ${w}.`, ...bits(`First ${w}, then ${w}, then ${w}.`)));
  dg("prizes", "Wow! The Dragon level is open! Tap the button at the top when you want to try it.");
  DRAGON_LADDER.forEach(r => { dg("prizes", `${r.name}! ${r.where}`, `${r.name}! It's yours!`); range(1, r.at).forEach(n => dg("prizes", `${r.name}. Win ${n} more at the Dragon level!`)); });
  Object.values(dragon).forEach(set => add(...set));
  return [...L];
})()
