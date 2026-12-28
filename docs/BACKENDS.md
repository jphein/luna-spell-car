# luna-spell-car — outside backends

Every outside service this project talks to, one row per provider (rule: every project with outside sources keeps this
file). The app itself holds no keys and calls only the Spell Car server it is pointed at (CLAUDE.md); the server is the
Cloudflare Worker in `worker/` (deployed from familiar, secrets in `worker/.secrets` there) or the optional
self-hosted `server/spellcar_server.py`. Token cells name the credential, never a value.

Status as of 2026-12-26 17:1x. "OFF" for Azure is relayed (Sen 17:1x, JP 17:10: Azure, Azure Speech included, is off
fleet-wide since 09:30), not measured from this lane: gpu0 has no Worker token (ssh to familiar is refused).

## The app's own features and what each one calls

| feature in the app | provider | endpoint | key source | status | free / offline path |
|---|---|---|---|---|---|
| **Movie Magic** (🎬 "make it move", Movie night, "Make all deck cards move") | Google Veo 3.1 lite, Gemini API, via the Worker `/animate` | `generativelanguage.googleapis.com/v1beta/models/veo-3.1-lite-generate-preview:predictLongRunning` | `GEMINI_API_KEY` Worker secret | **failing for Luna** (JP 17:09); cause not measured: Veo key, billing or quota, or the preview model retired. Paid per clip (~0.40 USD) | none in the fleet makes video; planned: an on-device "picture comes alive" movie (offline, free) when the server can't |
| Story Time | Azure OpenAI chat (Worker `/story`); in the claude.ai artifact, claude.ai's own `sample` | `<resource>.openai.azure.com/openai/deployments/<chat>/chat/completions` | `AZURE_OPENAI_KEY` Worker secret | **OFF** (Azure) | planned: forge-gateway chat, local Ember first (needs a public route, below); offline: built-in stories |
| AI pictures (Make a Creature ✨) | Azure OpenAI images (Worker `/image`) | `…/deployments/<image>/images/generations` | `AZURE_OPENAI_KEY` | **OFF** (Azure) | no free image backend found yet (below); hide the button when the probe says down |
| Magic paintbrush (repaint her drawing) | Azure OpenAI images/edits (Worker `/remix`) | `…/deployments/<image>/images/edits` | `AZURE_OPENAI_KEY` | **OFF** (Azure) | same as pictures |
| Neural voices | Azure Speech (Worker `/tts`) | `<region>.tts.speech.microsoft.com/cognitiveservices/v1` | `AZURE_SPEECH_KEY` | **OFF** (Azure). Not needed on the tablet: Rootha's voice (below) is used instead unless a grown-up sets cloud voices to "everything"; a server that doesn't answer is given up on after 4 s, then skipped for 60 s | tablet: the three rows below, all offline. Web page: the browser's own voice |
| Rootha's movies (family shorts) | Cloudflare R2 bucket `spellcar-clips` via the Worker `/shorts` | Worker only | `SPELLCAR_TOKEN` (app token) | live as far as known (no outside API) | downloaded once, plays offline |
| Spell Car server itself | Cloudflare Workers + KV `spellcar-state` + R2 | `https://spellcar.<subdomain>.workers.dev` | Cloudflare account (familiar) | live as far as known; `/health` reports a feature on when its key is SET, not when it works | — |
| Rootha's voice on the tablet, 1st: recorded lines | none at run time: clips of Piper `en_GB-cori-high` in `web/voice/` (`make test` prints how many), unpacked into the APK by `web/build.py` | build time only, when the pack is re-recorded: familiar's Wyoming Piper (LAN) or a local model (`tools/build_voice_pack.py`) | none | in the APK (#86); plays a line when every sentence in it is recorded | works offline |
| Rootha's voice on the tablet, 2nd: made on the tablet | none at run time: Piper `en_GB-cori-medium` in the APK, spoken by VoxSherpa engine-lib v2.11.1 + sherpa-onnx 1.13.4 | build time only: jitpack.io, github.com/k2-fsa/sherpa-onnx releases, repo1.maven.org (SHA-256 pinned in `tools/fetch_voice.py`) | none | in the APK (#80); speaks what isn't recorded: names she makes up, stories, new wording | works offline. engine-lib and espeak-ng are GPL-3.0, so the APK is shared under it; the voice's recordings are public domain |
| Rootha's voice on the tablet, 3rd: the tablet's own | Android TextToSpeech | none for an installed voice; voices marked "needs internet" use the tablet maker's service | none | used while Cori is still loading (after 12 s), if she can't load, if the tablet is too slow for her (from #89 on), or when a grown-up picks it | offline only if an English voice is installed on the tablet |
| Fonts (web build only) | Google Fonts | `fonts.googleapis.com` | none | live | the APK bundles Fredoka |
| PDF printing (web build only) | cdnjs jsPDF 2.5.1 | `cdnjs.cloudflare.com` | none | live | the APK vendors jsPDF |
| Stories in the claude.ai artifact | claude.ai `window.claude.use("sample")` | claude.ai | the viewer's claude.ai session | live in the artifact only | — |

## Where the free providers are, and why they are not wired yet

| provider | where | reachable from the car tablet? | reachable from the Worker? |
|---|---|---|---|
| forge-gateway (LiteLLM; local Ember first per MODEL-POLICY) | ubox0; admin UI `llm.realm.watch` for katana and familiar only | no (LAN / admin-only) | no |
| Piper `en_GB-cori-high` | familiar, Wyoming TCP :10200 (not HTTP) | not needed: its recordings are in the APK | no |
| a free image tier | not found: no image row in the 9 `docs/BACKENDS.md` on gpu0 (claude-code-switcher, dreamteam, livekit-voice, memorypalace, palace-daemon, raven, smol, teamclaude, vault-gate) | — | — |

Wiring them needs a public, authenticated route from the Worker to the gateway (voices no longer need one): deployed
infrastructure (DEPLOY-CHECKLIST + one xreview), built from familiar.

## Kept history

- 2026-12-10: skeleton from the repo's own files (Azure bridge, Azure Speech, Gemini).
- 2026-12-26: rewritten per feature after "Movie Magic didn't work" (JP 17:09).
- 2026-12-26: voice rows split by the order the tablet tries them (#80, #86).
