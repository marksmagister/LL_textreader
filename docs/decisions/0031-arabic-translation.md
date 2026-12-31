# 0031 — Arabic translation: by hand for added texts, Claude for the rest

31 December 2026. Noah asked whether the reader had a translation option; the
button was hidden for Arabic. He then asked for quick, solid translation,
including of the whole text, and said texts should be added with their English.

**Adding an Arabic text means writing its English in the same change**, one line per
sentence in `starters/ar_english.tsv`. `test_translation.py` fails until every
sentence of every starter has one. These lines are looked up each time, never
cached, so a correction shows at once.

**Anything else (pasted or imported) goes to Claude** when the English is asked
for: `claude-opus-5-6` through `claude -p` on Noah's subscription, because he
asked for Opus on his existing limits at no extra cost. The whole text is done in
one go up to 300 sentences and stored in `sentence_gloss`. OPUS-MT, used for the
other languages, is trained on Modern Standard Arabic and would misread
Palestinian.

**For the maintainer's account only** (the one linked to Authelia). A plan may not
serve other people, and Anthropic's
[terms](https://code.claude.com/docs/en/legal-and-compliance) tell app builders to
use API keys, so this rests on it being one person's own tool. If that stops being
true, use an API key instead (Max plans include monthly API credit).

The CLI gets no tools, no MCP, an empty HOME and none of the app's secrets.

## Setting it up on the box

- copy the `claude` binary to `/opt/ll-textreader/claude` (the service user cannot
  read another home) and set `LL_TEXTREADER_CLAUDE_BIN` to it in `.env`
- add `CLAUDE_CODE_OAUTH_TOKEN` to `.env` (mode 600), as wawatch does from
  `/etc/night-run/oauth-token`

Without both, only the hand-written English shows.
