// Unit tests for the Worker's /health provider probes with a stubbed env, KV and fetch (no wrangler, no network).
// Covers what wrangler dev can't fake: a KV that throws, a corrupt cache, and the clock. Run: node tests/test_worker_health.mjs
import worker from "../worker/src/index.js";

const TOKEN = "unit-test-token-0123456789";
const fails = [];
const check = (ok, msg) => { console.log((ok ? "  ok   " : "  FAIL ") + "worker-unit: " + msg); if (!ok) fails.push(msg); };

// Workers-only API that Node lacks (same contract: equal-length buffers, constant time not needed in a test).
if (!crypto.subtle.timingSafeEqual) crypto.subtle.timingSafeEqual = (a, b) => a.byteLength === b.byteLength && Buffer.from(a).equals(Buffer.from(b));
let now = Date.parse("2026-12-26T12:00:00Z");
Date.now = () => now;
let answers = {}, asked = [];
globalThis.fetch = async (url) => {
  const u = String(url); asked.push(u);
  const kind = u.includes("/openai/models") ? "models" : u.includes("/voices/list") ? "voices" : u.includes("/models/") ? "veo" : "other";
  return new Response("{}", { status: answers[kind] || 200 });
};
function kv(mode = {}) {
  const m = new Map();
  return { m,
    get: async k => { if (mode.getThrows) throw new Error("KV get 429"); return mode.corrupt && k === "health:probes" ? "{not json" : m.has(k) ? m.get(k) : null; },
    put: async (k, v) => { if (mode.putThrows) throw new Error("KV put 429: too many writes"); m.set(k, v); },
    list: async () => ({ keys: [], list_complete: true }) };
}
const clips = { head: async () => null, get: async () => null, list: async () => ({ objects: [], truncated: false }) };
function env(extra = {}, kvMode = {}) {
  return { SPELLCAR_TOKEN: TOKEN, AZURE_OPENAI_ENDPOINT: "https://aoai.example", AZURE_OPENAI_KEY: "k1", AZURE_OPENAI_CHAT_DEPLOYMENT: "chat",
           AZURE_OPENAI_IMAGE_DEPLOYMENT: "img", AZURE_SPEECH_KEY: "k2", AZURE_SPEECH_REGION: "westus", GEMINI_API_KEY: "k3",
           STATE: kv(kvMode), CLIPS: clips, ...extra };
}
async function health(e) {
  const r = await worker.fetch(new Request("https://w.example/health", { headers: { Authorization: "Bearer " + TOKEN } }), e);
  let body = null; try { body = await r.json(); } catch {}
  return [r.status, body];
}

// 1. A KV that refuses writes (Cloudflare's 1 write/s per key, or the daily cap) must not break /health.
{ answers = {}; const [st, h] = await health(env({}, { putThrows: true }));
  check(st === 200 && h && h.story === true && h.video === true, `KV put throwing: /health still answers 200 with features (${st})`); }
// 2. A corrupt cached value, or a KV read error, is treated as no cache.
{ answers = {}; const [st, h] = await health(env({}, { corrupt: true }));
  check(st === 200 && h && h.tts === true, `corrupt cache: /health still answers 200 (${st})`); }
{ answers = {}; const [st, h] = await health(env({}, { getThrows: true }));
  check(st === 200 && h && h.story === true, `KV get throwing: /health still answers 200 (${st})`); }
// 3. A failure is re-checked within a minute; a success stays cached for the full TTL.
{ const e = env(); answers = { veo: 503 }; asked = [];
  let [, h] = await health(e); check(h.video === false && /503/.test(h.down.video), "a 503 from Veo turns video off");
  answers = {}; now += 61_000; [, h] = await health(e);
  check(h.video === true && !h.down.video, "a failure is re-probed after 61 s and video comes back");
  const n = asked.length; now += 120_000; [, h] = await health(e);
  check(asked.length === n && h.video === true, "a success stays cached (no probes 2 minutes later)"); }
// 4. A speech endpoint override that isn't .../v1 is not probed (the replace can't find the voices list), so TTS isn't called down.
{ answers = { voices: 404, other: 404 }; asked = [];
  const [, h] = await health(env({ AZURE_SPEECH_ENDPOINT: "https://speech.example/cognitiveservices/v1?format=mp3", AZURE_SPEECH_REGION: "" }));
  check(h.tts === true && !asked.some(u => u.includes("speech.example")), `odd speech URL: not probed, tts stays on (${JSON.stringify(h.down)})`); }

// 5. The minute cron keeps the full TTL even while a provider is down: one dead key must not spend the KV write
//    budget (the free plan's daily writes) that /story, /image and /tts need.
{ const e = env(); answers = { veo: 503 }; let puts = 0; const put = e.STATE.put; e.STATE.put = async (k, v) => { if (k === "health:probes") puts++; return put(k, v); };
  const ctx = { waitUntil: p => p };
  for (let i = 0; i < 60; i++){ now += 60_000; await worker.scheduled({}, e, { waitUntil: p => { ctx.last = p; } }); await ctx.last; }
  check(puts <= 7, `cron with Veo down: ${puts} probe writes in an hour (a healthy server makes ~7)`); }

if (fails.length) { console.log(`\n${fails.length} worker unit test(s) failed`); process.exit(1); }
console.log("All worker unit tests passed");
