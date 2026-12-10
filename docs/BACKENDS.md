# luna-spell-car — outside backends

Tiered backlog of every outside source or service this project talks to (rule: every project with outside sources keeps this file).
Status: live · planned · idea. Account/plan: what it needs. Caveats: rights/terms. Token: the credential the call needs (name the vault item or the kind, never a value). Token-less by: a route that needs no credential, or "unclear".

| tier | backend | what for | account / plan | caveats | status | Token | Token-less by |
|---|---|---|---|---|---|---|---|
| real API | Azure OpenAI, chat and image deployments, through the optional self-hosted bridge server/spellcar_server.py | stories and pictures | Azure OpenAI resource; endpoint is a placeholder in server/.env.example:3 | the bridge is optional (CLAUDE.md:10); the app holds no API keys and adds no external hosts (CLAUDE.md:23) | live (optional) | AZURE_OPENAI_KEY (server/spellcar_server.py:11; server/.env.example:4) and AZURE_OPENAI_ENDPOINT (server/spellcar_server.py:10) | unclear |
| real API | Azure Speech, neural voices, through the same bridge | voices | Azure Speech resource; region named by AZURE_SPEECH_REGION (server/.env.example:12) | the bridge is optional (CLAUDE.md:10) | live (optional) | AZURE_SPEECH_KEY (server/spellcar_server.py:18; server/.env.example:11) | unclear |
| real API | Google Gemini API, generativelanguage.googleapis.com, through the bridge | use not stated in the lines read | Google AI account unclear | the bridge is optional (CLAUDE.md:10) | live (optional) | GEMINI_API_KEY (server/spellcar_server.py:20; server/README.md:48) | unclear |

## Where this came from

- Optional Azure bridge, stories, pictures, neural voices: CLAUDE.md:10.
- No keys in the app, no new external hosts: CLAUDE.md:23.
- Azure OpenAI variables and endpoint: server/spellcar_server.py:10-16, 42; server/.env.example:3-9.
- Azure Speech variables and endpoint: server/spellcar_server.py:18-19; server/.env.example:11-12.
- Gemini key and endpoint: server/spellcar_server.py:20-22; server/README.md:48.

Skeleton written 2026-12-10 from the repo's own files only; unclear cells are for the owner.
