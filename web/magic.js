/* Magic made on the tablet, with no server: living pictures, paintings, repaint styles, built-in stories, and Sky Trip.
   web/build.py puts this file into the app's script at the MAGIC mark, so it shares every name with web/app.html and
   goes through the same checks (tools/check.py). Apart from Sky Trip's little home-screen plane, nothing here runs until she taps something. */

/* ---------- living pictures ---------- */
/* Pictures she has made move. The tablet animates them itself; a real clip from the server takes over once there is one. */
const alive = load("luna_alive", {}), canMove = key => clipKeys.has(key) || !!alive[key];
function wake(key){ alive[key] = Date.now(); store("luna_alive", alive); }
/* A living picture: her own creatures hop and dance in front of their scene; card art and paintings sway while the
   camera wanders. It behaves like a <video> that has "ended". With reduce motion on, only the light and camera move. */
async function playAlive(box, c){
  const W = 640, H = 360, cv = newCanvas(W, H), x = cv.getContext("2d"), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  cv.setAttribute("role", "img"); cv.setAttribute("aria-label", c.name); box.innerHTML = ""; box.appendChild(cv);
  const p = c.pet && pets.find(q => q.id === c.id), dance = p && !(p.art && isImgData(p.art));
  const pic = dance ? petArt(p, "bg") : await loadImg(c.img), body = dance && petArt(p, "body"), S = newCanvas(W, H), sx = S.getContext("2d"); if (!cv.isConnected) return true;
  const r = seeded(c.name), cover = Math.max(W / pic.width, H / pic.height), wet = c.u > 0, hot = c.r > 0;
  const bits = Array.from({ length: 30 }, (_, i) => ({ x: r() * W, v: .5 + r(), s: 4 + r() * 8, o: r(), k: hot && (!wet || i % 2) ? "#FFB054" : wet ? "#BDE8FF" : rnd2(r, ["#fff", "#FFE27A", "#FFC2F0"]) }));
  const draw = t => {  // t: 0 to 1
    const s = t * magicMs / 1000, z = cover * (1.06 + .1 * Math.sin(t * 3.14)), w = pic.width * z, h = pic.height * z;
    sx.drawImage(pic, (W - w) / 2 + Math.sin(s * .5) * (w - W) / 2, (H - h) * (.3 - .22 * Math.cos(t * 6.28)), w, h);
    if (calm || dance) x.drawImage(S, 0, 0);
    else for (let y = 0; y < H; y += 6){ const q = 9 * Math.sin(y / 46 + s * 2.4); x.drawImage(S, 12, y, W - 24, 6, q - 10, y, W + 20, 6); }
    if (dance){
      const beat = s * 3.1, hop = calm ? 0 : Math.abs(Math.sin(beat)), land = calm ? 1 : 1 - .13 * Math.pow(1 - hop, 4), turn = !calm && t > .52 && t < .64 ? (t - .52) / .12 * 6.283 : 0;
      const cx = W / 2 + (calm ? 0 : Math.sin(s * .9) * 150), fy = H - 34;
      x.fillStyle = `rgba(30,10,60,${.28 - hop * .14})`; x.beginPath(); x.ellipse(cx, fy, 86 - hop * 26, 13, 0, 0, 7); x.fill();
      x.save(); x.translate(cx, fy - hop * 70 - 105); x.rotate(turn + (calm ? 0 : Math.sin(beat) * .1)); x.scale((Math.cos(s * .9) > 0 ? -1 : 1) * (2 - land), land); x.drawImage(body, -240, -185); x.restore();
    }
    const lx = (t * 2.6 % 1.3) * W * 1.3 - 200, g = x.createLinearGradient(lx, 0, lx + 170, 60); g.addColorStop(0, "#fff0"); g.addColorStop(.5, "#ffffff3a"); g.addColorStop(1, "#fff0"); x.fillStyle = g; x.fillRect(0, 0, W, H);
    bits.forEach(b => { const y = H + 20 - ((s * 42 * b.v + b.o * 420) % 420), bx = b.x + (calm ? 0 : Math.sin(s * 2 + b.o * 9) * 14); x.globalAlpha = .4 + .5 * Math.abs(Math.sin(s * 2 + b.o * 6)); x.fillStyle = x.strokeStyle = b.k;
      if (wet && b.k === "#BDE8FF"){ x.lineWidth = 2; x.beginPath(); x.arc(bx, y, b.s, 0, 7); x.stroke(); } else x.fill(new Path2D(spark4(bx, y, b.s))); });
    x.globalAlpha = 1;
    if (t > .84 && !calm){ const q = (t - .84) / .16; for (let i = 0; i < 14; i++){ const a = i / 14 * 6.283; x.globalAlpha = 1 - q; x.fillStyle = RAINBOW[i % 7]; x.fill(new Path2D(star5(W / 2 + Math.cos(a) * q * 330, H / 2 + Math.sin(a) * q * 210, 15))); } x.globalAlpha = 1; }
    if (t < .05){ x.fillStyle = `rgba(30,16,51,${1 - t / .05})`; x.fillRect(0, 0, W, H); }
  };
  const run = () => {
    let at = 0, last = performance.now(), end = false; const mine = cv._run = {}; tone([523, 659, 784, 1047], .16, "sine", .2, .08);
    const step = now => {
      if (!cv.isConnected || cv._run !== mine) return;
      if (now - last >= 30){ at = Math.min(magicMs, at + Math.min(120, now - last)); last = now; draw(at / magicMs); }  // about 30 pictures a second: easy on an old tablet
      if (at < magicMs) requestAnimationFrame(step); else if (!end){ end = true; cv.dispatchEvent(new Event("ended")); }
    };
    draw(0); requestAnimationFrame(step);
  };
  run(); return true;
}
/* The best movie there is of this card: the real clip, or the living picture. */
function playMovie(box, c){
  const key = clipKeyFor(c); if (c.short || clipKeys.has(key)) return playClipIn(box, key, c.img);
  return alive[key] ? playAlive(box, c) : Promise.resolve(false);
}

/* ---------- the tablet's own paintbrush: no server needed ---------- */
function loadImg(src){ return new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = src; }); }
const glint = (x, r, W, H, n, cols, size = 8) => { for (let i = 0; i < n; i++){ x.fillStyle = cols[i % cols.length]; x.fill(new Path2D(spark4(r() * W, r() * H, size * (.4 + r())))); } };
const RAINBOW = ["#FF5C7A", "#FF9F45", "#FFD84D", "#5BD67A", "#4DB5FF", "#8E6BFF", "#E66BFF"];
/* Her creature painted into its scene. Each magic word changes the picture; each tap (seed) paints a new one. */
function paintMagic(d, seed = Math.floor(Math.random() * 1e9)){
  const r = seeded("magic" + seed), has = k => (d.words || []).includes(k), W = 480, H = 360;
  const cv = newCanvas(W, H), x = cv.getContext("2d"); x.drawImage(petArt(d, "bg"), 0, 0);
  const px = x.getImageData(0, 0, W, H).data;
  for (let i = 0; i < 900; i++){  // brush dabs in the scene's own colors
    const sx = r() * W | 0, sy = r() * H | 0, o = (sy * W + sx) * 4, k = r() * 40 - 16;
    x.fillStyle = `rgba(${px[o] + k | 0},${px[o + 1] + k | 0},${px[o + 2] + k | 0},.55)`; x.beginPath(); x.ellipse(sx, sy, 9 + r() * 18, 3 + r() * 5, r() * 1.2 - .6, 0, 7); x.fill();
  }
  for (let i = 0; i < 5; i++){ x.fillStyle = `rgba(255,255,255,${.05 + r() * .08})`; const a = r() * W; x.beginPath(); x.moveTo(a, -10); x.lineTo(a - 120 + r() * 60, H); x.lineTo(a - 40 + r() * 90, H); x.fill(); }  // sunbeams
  [0, 1, 2].forEach(i => emoAt(x, rnd2(r, ["🦋", "🌟", "🎈", "🐞", "🍄", "🌷", "☁️", "🐥", "🌸", "💜"]), 26 + r() * 22, i === 1 ? 430 - r() * 40 : 40 + r() * 50, 50 + r() * 260, r() * .6 - .3));
  const body = newCanvas(W, H), b = body.getContext("2d"); b.drawImage(petArt(d, "body"), 0, 0); b.globalCompositeOperation = "source-atop";
  if (has("polka")) for (let i = 0; i < 60; i++){ b.fillStyle = i % 2 ? "rgba(255,255,255,.85)" : "rgba(255,110,170,.8)"; b.beginPath(); b.arc((i % 10) * 34 + 80 + (i / 10 | 0) % 2 * 17, (i / 10 | 0) * 40 + 80, 8, 0, 7); b.fill(); }
  if (has("stars")) for (let i = 0; i < 34; i++){ b.fillStyle = i % 3 ? "#FFE27A" : "#fff"; b.fill(new Path2D(star5(120 + r() * 240, 70 + r() * 230, 8 + r() * 8))); }
  if (has("glittery")) glint(b, r, W, H, 260, ["#fff", "#FFE27A", "#FFC2F0", "#BDEBFF"], 9);
  const size = (has("tiny") ? .5 : 1) * (has("giant") ? 1.25 : 1) * (has("baby") ? .68 : 1), tilt = (has("sleepy") ? -.3 : 0) + (has("silly") ? .38 : 0), up = has("happy") ? 26 : 0;
  x.save(); x.translate(240, 300 - up); x.scale(size, size); x.rotate(tilt); x.translate(-240, -300);
  if (has("rainbow")) [-1, 1].forEach(side => RAINBOW.forEach((c, i) => { x.save(); x.translate(240, 190); x.rotate(side * (.35 + i * .2)); x.fillStyle = c + "D0"; x.beginPath(); x.ellipse(0, -112, 20, 104 - i * 5, 0, 0, 7); x.fill(); x.restore(); }));
  if (has("fluffy")){  // a soft white cloud of fur around her creature
    const f = newCanvas(W, H), y = f.getContext("2d"); y.drawImage(petArt({ ...d, acc: "none" }, "body"), 0, 0); y.globalCompositeOperation = "source-in"; y.fillStyle = "#fff"; y.fillRect(0, 0, W, H);
    for (let i = 0; i < 28; i++){ const a = i / 28 * 6.283, q = i % 2 ? 20 : 12; x.globalAlpha = .5; x.drawImage(f, Math.cos(a) * q, Math.sin(a) * q); } x.globalAlpha = 1;
  }
  x.drawImage(body, 0, 0);
  if (has("fancy")){ emoAt(x, "🎀", 62, 205, 268); emoAt(x, "💎", 34, 262, 278); }
  if (has("baby")) emoAt(x, "🍼", 84, 352, 250, .4);
  if (has("silly")) emoAt(x, "🍌", 84, 232, 66, -.5);
  if (has("sleepy")) emoAt(x, "💤", 84, 110, 84);
  x.restore();
  if (has("giant")) [60, 200, 400].forEach(tx => emoAt(x, "🌲", 40, tx, 334));
  if (has("tiny")) [120, 372].forEach(tx => emoAt(x, "🍄", 110, tx, 285));
  if (has("happy")) for (let i = 0; i < 12; i++){ const a = i / 12 * 6.283; emoAt(x, i % 2 ? "💛" : "🌼", 26, 240 + Math.cos(a) * 205, 180 + Math.sin(a) * 145, a); }
  glint(x, r, W, H, 34, ["#ffffffcc", "#FFF1B8cc"], 7);
  return cv;
}
const rnd2 = (r, a) => a[Math.floor(r() * a.length)];
/* Four ways to repaint her own drawing, one after the other. Paper white becomes the style's background; "ink" is
   everything she drew, on see-through paper, laid over the effect so her lines and faces always show. */
const STYLES = [
  ["rainbow glitter", (x, src, W, H, r, at, ink) => {
    const g = x.createLinearGradient(0, 0, W, H); RAINBOW.forEach((c, i) => g.addColorStop(i / 6, c)); x.fillStyle = "#fff"; x.fillRect(0, 0, W, H);
    x.globalAlpha = .5; x.fillStyle = g; x.fillRect(0, 0, W, H); x.globalAlpha = 1; x.drawImage(ink, 0, 0); glint(x, r, W, H, 150, ["#ffffffE0", "#FFF3B0E0", "#FFD6F6E0"], W / 55); }],
  ["stained glass", (x, src, W, H, r, at, ink) => {
    const n = 26, m = Math.round(n * H / W), P = []; for (let j = 0; j <= m; j++) for (let i = 0; i <= n; i++) P.push([(i + (i % n ? r() * .7 - .35 : 0)) * W / n, (j + (j % m ? r() * .7 - .35 : 0)) * H / m]);
    x.strokeStyle = "#2B1650"; x.lineWidth = W / 260; x.lineJoin = "round";
    const tri = (...q) => { const cx = (q[0][0] + q[1][0] + q[2][0]) / 3, cy = (q[0][1] + q[1][1] + q[2][1]) / 3, [R, G, B, L] = at(cx, cy), k = .82 + r() * .3;
      x.fillStyle = L > 225 ? `hsl(${(cx / W * 130 + cy / H * 90 + 190) % 360} 85% ${72 + r() * 12}%)` : `rgb(${R * k | 0},${G * k | 0},${B * k | 0})`;
      x.beginPath(); q.forEach(([a, b], i) => i ? x.lineTo(a, b) : x.moveTo(a, b)); x.closePath(); x.fill(); x.stroke(); };
    for (let j = 0; j < m; j++) for (let i = 0; i < n; i++){ const a = j * (n + 1) + i, b = a + n + 1; tri(P[a], P[a + 1], P[b]); tri(P[a + 1], P[b + 1], P[b]); }
    x.globalAlpha = .62; x.drawImage(ink, 0, 0); x.globalAlpha = 1; }],
  ["starry night", (x, src, W, H, r, at, ink) => {
    x.fillStyle = "#16205E"; x.fillRect(0, 0, W, H); x.lineCap = "round"; const u = W / 480;
    for (let i = 0; i < 5200; i++){ const a = r() * W, b = r() * H, [R, G, B, L] = at(a, b), sky = L > 225, t = Math.atan2(b - H * .4, a - W * .5) + 1.57 + Math.sin(a / W * 9) * .5, q = (sky ? 13 : 6) * u;
      x.strokeStyle = sky ? rnd2(r, ["#22348C", "#2F55B8", "#3E7BD6", "#1B2670", "#6AA9E8"]) : `rgb(${Math.min(255, R + 40 + r() * 30) | 0},${Math.min(255, G + 40 + r() * 30) | 0},${Math.min(255, B + 40 + r() * 30) | 0})`;
      x.lineWidth = (sky ? 3 : 4) * u; x.beginPath(); x.moveTo(a - Math.cos(t) * q, b - Math.sin(t) * q); x.lineTo(a + Math.cos(t) * q, b + Math.sin(t) * q); x.stroke(); }
    x.globalAlpha = .6; x.drawImage(ink, 0, 0); x.globalAlpha = 1;
    for (let i = 0; i < 11; i++){ const a = r() * W, b = r() * H, q = (10 + r() * 14) * u; if (at(a, b)[3] <= 225) continue; const g = x.createRadialGradient(a, b, 1, a, b, q); g.addColorStop(0, "#FFF6B8"); g.addColorStop(.4, "#FFD24DCC"); g.addColorStop(1, "#FFD24D00"); x.fillStyle = g; x.fillRect(a - q, b - q, q * 2, q * 2); } }],
  ["neon lights", (x, src, W, H) => {
    const s0 = newCanvas(W, H), y = s0.getContext("2d"); y.drawImage(src, 0, 0, W, H); const im = y.getImageData(0, 0, W, H), a = im.data, L = new Float32Array(W * H);
    for (let i = 0; i < L.length; i++) L[i] = (a[i * 4] * 3 + a[i * 4 + 1] * 5 + a[i * 4 + 2] * 2) / 10;
    for (let j = 0; j < H; j++) for (let i = 0; i < W; i++){ const o = j * W + i, e = i > 1 && j > 1 && i < W - 2 && j < H - 2 ? Math.min(1, (Math.abs(L[o - 2] - L[o + 2]) + Math.abs(L[o - 2 * W] - L[o + 2 * W])) / 90) : 0, h = (i / W + j / H) * 3.14;
      const ink = L[o] < 225 ? .35 : 0, c = [150 + 105 * Math.sin(h), 150 + 105 * Math.sin(h + 2.1), 150 + 105 * Math.sin(h + 4.2)], base = [24, 10, 52];
      for (let k = 0; k < 3; k++) a[o * 4 + k] = base[k] + a[o * 4 + k] * ink + c[k] * e; }
    y.putImageData(im, 0, 0); x.drawImage(s0, 0, 0); x.globalCompositeOperation = "lighter"; x.filter = `blur(${W / 90}px)`; x.drawImage(s0, 0, 0); x.filter = "none"; x.globalCompositeOperation = "source-over"; }],
];
let styleNext = 0;
async function repaint(src, max){
  const im = await loadImg(src), sc = Math.min(1, max / Math.max(im.width, im.height)), W = Math.round(im.width * sc), H = Math.round(im.height * sc);
  const s0 = newCanvas(W, H), y = s0.getContext("2d"); y.fillStyle = "#fff"; y.fillRect(0, 0, W, H); y.drawImage(im, 0, 0, W, H); const px = y.getImageData(0, 0, W, H).data;
  const at = (a, b) => { const o = ((Math.min(H - 1, Math.max(0, b | 0))) * W + Math.min(W - 1, Math.max(0, a | 0))) * 4, R = px[o], G = px[o + 1], B = px[o + 2]; return [R, G, B, Math.min(R, G, B)]; };
  const ink = newCanvas(W, H), iy = ink.getContext("2d"), id = iy.createImageData(W, H);
  for (let i = 0; i < px.length; i += 4){ id.data.set([px[i], px[i + 1], px[i + 2], Math.max(0, Math.min(255, (242 - Math.min(px[i], px[i + 1], px[i + 2])) * 6))], i); } iy.putImageData(id, 0, 0);
  const [name, paint] = STYLES[styleNext++ % STYLES.length], cv = newCanvas(W, H); paint(cv.getContext("2d"), s0, W, H, seeded(name + W), at, ink);
  return { name, img: cv.toDataURL("image/jpeg", 0.82) };
}

/* ---------- built-in stories ---------- */
/* Stories the tablet tells by itself: a plot from web/pack.json, told about her friends in the place she picked. */
const NUM = "zero one two three four five six seven eight nine ten".split(" ");
function tellStory(plot, placeId, names){
  const u = 1 + Math.floor(Math.random() * 5), r = 1 + Math.floor(Math.random() * 5);
  const f = { ...PACK.fills[placeId], A: names[0], B: names[1], u: NUM[u], r: NUM[r], sum: NUM[u + r] };
  const fill = t => t.replace(/\{(\w+)(!?)\}/g, (_, k, up) => up ? f[k][0].toUpperCase() + f[k].slice(1) : f[k]);
  return { plot: plot.id, title: fill(plot.title), body: fill(plot.body) };
}
function packStory(chosen, opts){
  const told = stories.slice(0, PACK.stories.length - 1).map(x => x.plot), fresh = PACK.stories.filter(x => !told.includes(x.id));
  const other = chosen[1] || rnd(opts.filter(o => o !== chosen[0] && o.name !== chosen[0].name));
  return tellStory(rnd(fresh), storyWhere, [chosen[0].name, other.name]);
}

/* ---------- SKY TRIP: six clouds, six spoken puzzles, a new sky friend at each ----------
   The first landing brings out a quiet moon; tapping it opens the Night Flight (harder puzzles, one friend more).
   sky = { f: friends found, n: day landings, m: night landings }. Nothing is timed and nothing is ever lost. */
const sky = Object.assign({ f: {}, n: 0, m: 0 }, load("luna_sky", {}));
const trip = { i: 0, night: false, list: [], q: null, done: false, spins: 0 };
const TRIP_KINDS = ["next", "sum", "odd", "riddle", "most", "peek"];
const SKY_PRIZES = [{ at: 8, own: "acc:plane", emo: "✈️", name: "Little airplane", where: "Your creatures can wear it! Find it in Make a Creature." },
                    { at: 16, own: "theme:sky", emo: "🌅", name: "Sunset sky colors", where: "Find them in the Star Shop!" },
                    { at: 24, emo: "🏅", name: "Captain's medal", where: "You found every sky friend, Captain Luna!" }];
const shuffled = a => a.map(v => [Math.random(), v]).sort((x, y) => x[0] - y[0]).map(q => q[1]);
const SKY_THINGS = [["☁️", "cloud"], ["⭐", "star"], ["🌙", "moon"], ["🎈", "balloon"], ["🦋", "butterfly"], ["☀️", "sun"], ["🌈", "rainbow"], ["🐦", "bird"]];
const SORTS = [["an animal", [["🐶", "dog"], ["🐱", "cat"], ["🐰", "bunny"], ["🦊", "fox"], ["🐼", "panda"]]], ["something to eat", [["🍎", "apple"], ["🍕", "pizza"], ["🍪", "cookie"], ["🍓", "strawberry"], ["🍌", "banana"]]],
               ["something to ride", [["✈️", "airplane"], ["🚗", "car"], ["🚂", "train"], ["🚲", "bike"], ["⛵", "boat"]]], ["something to wear", [["👒", "hat"], ["👟", "shoe"], ["👗", "dress"], ["👕", "shirt"], ["👓", "glasses"]]]];
const choice = ([e, label]) => ({ e, label });
/* One puzzle: what she hears, what she sees, and picture answers (opts) with exactly one right. lv is 1 to 5. */
function tripPuzzle(kind, lv, night){
  const q = { kind, show: "" }, ask = (right, wrong) => { q.opts = shuffled([right, ...wrong].map(choice)); q.right = q.opts.findIndex(o => o.label === right[1]); };
  const row = a => `<div class="skyrow">${a.map(e => `<span>${e}</span>`).join("")}</div>`, int = (a, b) => a + Math.floor(Math.random() * (b - a + 1));
  if (kind === "next"){
    const [a, b, c, d] = shuffled(SKY_THINGS), unit = rnd(night ? [[a, b, c], [a, a, b, c], [a, b, b, c]] : lv > 2 ? [[a, b, c], [a, a, b], [a, b, b]] : [[a, b], [a, a, b], [a, b, b]]);
    const len = unit.length * 2 + int(0, unit.length - 1), seq = Array.from({ length: len }, (_, i) => unit[i % unit.length]), right = unit[len % unit.length];
    q.seq = seq.map(x => x[1]); q.show = row([...seq.map(x => x[0]), "❓"]); q.say = `What comes next? ${q.seq.join(", ")}. And then?`;
    ask(right, [a, b, c, d].filter(x => x !== right).slice(0, 2));
  } else if (kind === "sum"){
    const [e, name] = rnd([["🐦", "birds"], ["🎈", "balloons"], ["⭐", "stars"], ["🦋", "butterflies"]]), top = night ? 6 + lv : 3 + lv, a = int(2, top), b = int(1, top), away = night ? int(Math.max(1, a + b - 20), Math.min(5, a + b - 1)) : 0, n = a + b - away;
    q.show = `<div class="skysum"><span>${e.repeat(a)}</span><b>+</b><span>${e.repeat(b)}</span>${away ? `<b>−</b><span class="away">${e.repeat(away)}</span>` : ""}</div>`;
    q.say = `${a} ${name}, and ${b} more. ${away ? `Then ${away} fly away. How many are left?` : "How many altogether?"}`;
    const near = shuffled([n - 2, n - 1, n + 1, n + 2].filter(v => v >= 0)).slice(0, 2); ask([n, String(n)], near.map(v => [v, String(v)]));
  } else if (kind === "odd"){
    const [s, t] = shuffled(SORTS), same = shuffled(s[1]).slice(0, 3); q.say = "Which one doesn't belong with the others?"; q.why = `The others are each ${s[0]}.`; ask(rnd(t[1]), same);
  } else if (kind === "riddle"){
    const r = rnd(PACK.riddles.filter(x => !!x.night === night)); q.say = r.q; ask(r.a, r.w);
  } else if (kind === "most"){
    const few = Math.random() < (night ? .6 : .3), mid = int(3, 4 + lv + (night ? 3 : 0)), gap = lv > 2 || night ? 1 : 2, v = [mid, mid + gap, mid + gap * 2], right = few ? v[0] : v[2], dots = n => [`<span class="skydots">${"<i></i>".repeat(n)}</span>`, String(n)];
    q.say = `Which cloud has the ${few ? "fewest" : "most"} gold dots?`; ask(dots(right), v.filter(x => x !== right).map(dots));
  } else {
    const set = shuffled(SKY_THINGS).slice(0, night ? 5 : lv > 2 ? 4 : 3), gone = rnd(set), left = shuffled(set.filter(x => x !== gone));
    q.first = row(set.map(x => x[0])); q.show = row([...left.map(x => x[0]), "💨"]); q.say = `Look carefully! ${set.map(x => x[1]).join(", ")}. Tap ready, and one will hide.`; q.then = "Whoosh! Which one is hiding?";
    ask(gone, shuffled(SKY_THINGS.filter(x => !set.includes(x)).concat(night ? [] : left)).filter((x, i, all) => all.indexOf(x) === i).slice(0, 2));
  }
  return q;
}
function saveSky(){ store("luna_sky", sky); }
/* The next sky friend she hasn't met. Returns nothing once she has them all. */
function skyFriend(){
  const f = rnd(PACK.friends.filter(x => !sky.f[x.id])); if (!f) return null;
  sky.f[f.id] = Date.now(); saveSky();
  const n = Object.keys(sky.f).length;
  SKY_PRIZES.forEach(p => {
    if (n < p.at || (p.own ? owned[p.own] : n !== p.at)) return;
    if (p.own){ owned[p.own] = Date.now(); store("luna_owned", owned); renderAccRow(); }
    queueCelebrate({ emo: p.emo, title: `${p.name}!`, sub: p.where, spoken: `${n} sky friends! You won the ${p.name}! ${p.where}` });
  });
  renderAlbum(); return f;
}
function renderAlbum(){
  const A = $("tpAlbum"), n = Object.keys(sky.f).length; A.innerHTML = ""; $("tpCount").textContent = `${n} of ${PACK.friends.length}`;
  PACK.friends.forEach(f => { const got = !!sky.f[f.id], b = document.createElement("button"); b.textContent = got ? f.e : "❓"; b.setAttribute("aria-label", got ? f.name : "A sky friend to find");
    b.onclick = () => say(got ? `${f.name}!` : "Somebody is hiding here! Fly to more clouds to find them."); A.appendChild(b); });
  $("tpMoon").classList.toggle("hidden", !sky.n);
}
/* Back from another game in the middle of a flight: carry on where she was. */
function tripEnter(){ if (trip.q && trip.i){ renderAlbum(); renderPath(); $("tpQ").onclick(); } else tripOpen(); }
function tripOpen(night = false, found = ""){
  Object.assign(trip, { i: 0, night, done: false, list: shuffled(TRIP_KINDS) }); $("trip").classList.toggle("night", night); renderAlbum();
  const hello = found + (night ? "The Night Flight! Shhh, the stars are out, and the puzzles are trickier. " : "Welcome aboard, Captain Luna! Let's visit six clouds. ");
  if (window.__quietCelebrations) return tripCloud(hello);
  tripCloud(null); const q = trip.q, to = night ? "the moon" : "the clouds";
  showCelebrate({ emo: night ? "🌙" : "✈️", title: "Your boarding pass!", sub: `Seat 1A. Off to ${to}!`, spoken: `${found}Here is your boarding pass, Captain Luna! Off to ${to}!`,
    boarding: { name: "Luna", from: "Home", to: night ? "The moon" : "The clouds", gate: "A" + (sky.n + sky.m + 1), seat: "1A" }, then: () => { if (current === "trip" && trip.q === q) say(hello.slice(found.length) + q.say); } });
}
function renderPath(){
  $("tpPath").innerHTML = trip.list.map((_, i) => `<i class="${i < trip.i ? "been" : ""}">${i < trip.i ? "⭐" : "☁️"}</i>`).join("") + "<i>🏝️</i>";
  $("tpPlane").style.left = `${Math.min(trip.i, 6) * 11.6}%`;
}
function tripCloud(hello = ""){
  const q = trip.q = tripPuzzle(trip.list[trip.i], gameLevel("trip"), trip.night); trip.done = false; renderPath();
  $("tpNext").classList.add("hidden"); $("tpAns").innerHTML = ""; $("tpQ").textContent = q.say; $("tpShow").innerHTML = q.first || q.show;
  $("tpReady").classList.toggle("hidden", !q.first); if (!q.first) tripAnswers();
  if (hello !== null) say(hello + q.say);
}
function tripAnswers(){
  const q = trip.q, A = $("tpAns"); A.classList.toggle("four", q.opts.length === 4);
  q.opts.forEach((o, i) => { const b = document.createElement("button"); b.className = "ans"; b.innerHTML = o.e; b.setAttribute("aria-label", q.kind === "most" ? `${o.label} dots` : o.label); b.onclick = () => tripTap(i, b); A.appendChild(b); });
}
function tripTap(i, b){
  const q = trip.q; if (trip.done) return;
  if (i !== q.right){ boop(); b.classList.remove("wrong"); void b.offsetWidth; b.classList.add("wrong"); say(`${q.kind === "most" ? "" : `Not ${q.opts[i].label}. `}Try again! ${q.then || q.say}`); return; }
  trip.done = true; b.classList.add("right"); addStar(); trip.i++; renderPath(); chime(); burst(20);
  const f = skyFriend();
  $("tpShow").innerHTML = `<div class="skygift">${f ? f.e : "🎁"}</div>`; $("tpQ").textContent = f ? `${f.name} wants to fly with you!` : "All your sky friends cheer for you!";
  $("tpNext").textContent = trip.i < 6 ? "Fly on! ✈️" : "Land the plane! 🏝️"; $("tpNext").classList.remove("hidden");
  say(`Yes! ${q.why || ""} You found a present. ${f ? `It's ${f.name}!` : "All your sky friends cheer for you!"}`);
}
/* The end-of-flight surprise: a postcard of her own creature looking out of the plane. */
function postcard(){
  const W = 480, H = 360, cv = newCanvas(W, H), x = cv.getContext("2d"), g = x.createLinearGradient(0, 0, 0, H), n = trip.night, p = pets.length ? rnd(pets) : null;
  (n ? ["#0B1040", "#3B2A86", "#A05BC8"] : ["#4FB3F6", "#BDE6FF", "#FFE9C9"]).forEach((c, i) => g.addColorStop(i / 2, c)); x.fillStyle = g; x.fillRect(0, 0, W, H);
  const r = seeded("post" + Math.random()); if (n) for (let i = 0; i < 60; i++){ x.fillStyle = "#fff"; x.globalAlpha = r(); x.fillRect(r() * W, r() * H * .8, 2, 2); } x.globalAlpha = 1;
  emoAt(x, n ? "🌙" : "☀️", 62, 420, 60); if (!n) emoAt(x, "🌈", 90, 70, 80);
  for (let i = 0; i < 6; i++) emoAt(x, "☁️", 60 + r() * 50, i * 96 + r() * 30, 270 + r() * 60);
  x.fillStyle = "#fff"; x.strokeStyle = "#7B4BE0"; x.lineWidth = 6; x.beginPath(); x.moveTo(60, 190); x.quadraticCurveTo(70, 120, 200, 116); x.lineTo(330, 116); x.quadraticCurveTo(430, 130, 440, 190); x.quadraticCurveTo(400, 236, 250, 236); x.lineTo(110, 232); x.quadraticCurveTo(70, 226, 60, 190); x.fill(); x.stroke();
  x.fillStyle = "#C9A7FF"; x.beginPath(); x.moveTo(66, 180); x.lineTo(34, 92); x.lineTo(92, 100); x.lineTo(130, 140); x.closePath(); x.fill(); x.stroke();
  x.fillStyle = "#FF8FD0"; x.beginPath(); x.moveTo(220, 214); x.lineTo(160, 296); x.lineTo(216, 292); x.lineTo(320, 214); x.closePath(); x.fill(); x.stroke();
  const found = shuffled(PACK.friends.filter(f => sky.f[f.id])).slice(0, 2);
  [150, 235, 335].forEach((wx, i) => { const q = i === 2 ? 40 : 28; x.fillStyle = "#DDF3FF"; x.beginPath(); x.arc(wx, 168, q, 0, 7); x.fill(); x.stroke();
    if (i < 2){ if (found[i]) emoAt(x, found[i].e, 36, wx, 170); return; }
    x.save(); x.beginPath(); x.arc(wx, 168, q - 3, 0, 7); x.clip(); x.drawImage(p ? petArt(p, "body") : petArt({ kind: "unicorn", color: "P" }, "body"), wx - 66, 118, 132, 99); x.restore(); });
  x.font = "700 30px Fredoka,sans-serif"; x.textAlign = "center"; x.lineWidth = 6; x.strokeStyle = "#2B1650"; x.fillStyle = "#FFE27A"; const t = n ? "Captain Luna's Night Flight" : "Captain Luna's Sky Trip"; x.strokeText(t, W / 2, 340); x.fillText(t, W / 2, 340);
  return cv.toDataURL("image/jpeg", .85);
}
function tripLand(){
  const first = trip.night ? !sky.m : !sky.n; if (trip.night) sky.m++; else sky.n++; saveSky();
  const extra = trip.night ? skyFriend() : null, img = postcard(); let kept = false;
  if (first){ drawings.push({ id: "p" + Date.now().toString(36), img, at: Date.now() }); kept = store("luna_drawings", drawings); if (!kept) drawings.pop(); }
  const more = (extra ? `${extra.name} came along, too! ` : "") + (kept ? "Your postcard is in Art Studio. " : "");
  addStar(2); starShower(); renderAlbum();
  showCelebrate({ img, title: "Happy landing, Captain Luna!", sub: more + "+2 stars", spoken: `Happy landing, Captain Luna! Here is your postcard! ${more}${first && !trip.night ? "And look, is that a moon up there?" : ""}` });
  const night = trip.night; Object.assign(trip, { i: 0, night: false }); $("trip").classList.remove("night");
  trip.list = shuffled(TRIP_KINDS); trip.q = null; trip.done = true; renderPath(); $("tpAns").innerHTML = ""; $("tpShow").innerHTML = `<div class="skygift">${night ? "🌙" : "🏝️"}</div>`;
  $("tpQ").textContent = "Where shall we fly next?"; $("tpNext").textContent = "Fly again! ✈️"; $("tpNext").classList.remove("hidden");
}
$("tpNext").onclick = () => { if (!trip.q) tripOpen(); else if (trip.i < 6) tripCloud(); else tripLand(); };
$("tpReady").onclick = () => { const q = trip.q; $("tpReady").classList.add("hidden"); $("tpShow").innerHTML = q.show; $("tpQ").textContent = q.then; tripAnswers(); tick(6); say(q.then); };
$("tpQ").onclick = () => say(trip.q && !trip.done ? (trip.q.first && !$("tpReady").classList.contains("hidden") ? trip.q.say : trip.q.then || trip.q.say) : $("tpQ").textContent);
$("tpMoon").onclick = () => { tripOpen(true, findEgg("moon") ? "You found the secret moon! " : ""); };
$("tpPlane").onclick = () => {
  const b = $("tpPlane"); tick(++trip.spins + 2); b.classList.remove("roll"); void b.offsetWidth; b.classList.add("roll");
  if (trip.spins >= 5){ trip.spins = 0; if (!findEgg("roll")) say("Wheee! A barrel roll!"); }
};
/* Now and then a little plane crosses the top of the home screen. Catching it is a secret. */
function flyby(){
  if (current !== "home" || $("flyby") || document.querySelector(".celebrate:not(.hidden),.pmodal:not(.hidden),.paint:not(.hidden)")) return;
  const b = document.createElement("button"); b.id = "flyby"; b.textContent = "✈️"; b.setAttribute("aria-label", "A little plane");
  b.onclick = () => { b.remove(); if (!findEgg("plane")){ starShower(); say("You caught the little plane again! Wheee!"); } };
  b.onanimationend = () => b.remove(); setTimeout(() => b.remove(), 14000); document.body.appendChild(b);
}
if (!window.__noDailyHello){ setTimeout(flyby, 20000); setInterval(flyby, 75000); }  // tests call flyby() themselves
