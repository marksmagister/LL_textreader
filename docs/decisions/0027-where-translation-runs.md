# 0027 — Where translation runs

**Decided 24 December 2026: the same models on CTranslate2.** Built the same day.
Asked 24 December 2026: is there a better way to host it, for example through Claude,
and is prompt injection a worry?

Only page translation is in question. Looking up a word uses the Wiktionary data on
the box and never calls a translator.

**Recommended and chosen: keep the same OPUS-MT models and run them with CTranslate2.** Free,
private, nothing to sign up for, and the memory problem goes away. If the English is
not good enough, the next step is the Claude API, not the subscription.

| | before (torch) | CTranslate2 | free translation API | Claude API (Haiku 5.5) | Claude subscription (`claude -p`) |
|---|---|---|---|---|---|
| quality, FR/IT/RU (judgement, not measured) | fair; weakest on idiom | same | good | best | best |
| memory on the box | about 1.1GB | about 200MB | none | none | a CLI process per page, not measured |
| speed per page | seconds, more on first use | faster (0.9s for 16 sentences here) | about a second, not measured | a few seconds, not measured | slowest: starts a CLI each time, not measured |
| cost | free | free | free within limits | about $0.00025 a page | no money; uses the 5-hour and weekly limits |
| text leaves the box | no | no | yes | yes | yes |
| when unavailable | only if the box is down | same | no new translations | no new translations | also whenever the limit is used up |

Translations already made are stored, so they survive any outage.

## Free APIs

- **Azure Translator F0:** 2 million characters a month, about 1,300 pages. Microsoft
  says submitted text is not stored. Needs an Azure account.
- **Google Cloud Translation:** 500,000 a month as a credit, then $20 per million,
  so going over costs money. Needs a billing account.
- **DeepL:** the monthly free API plan can no longer be bought. What is left is
  1 million characters once.

## Claude

- **API key.** $0.10 per million tokens in, $0.50 out; 1,000 pages is about $0.25.
  Max plans include $100 of API credit a month, which would cover it (Pro does not).
- **Subscription.** `claude -p` still draws on plan limits; a move to a separate
  credit was announced and paused. Anthropic's terms allow ordinary individual use
  and forbid serving other people through your plan, so this stops being allowed the
  day a second reader translates. Developers of apps are told to use API keys.

## Prompt injection

Imported pages are strangers' text, so assume one contains instructions.

- **OPUS-MT, either engine:** none. It can only translate them.
- **A translation API:** none worth the name.
- **Claude with no tools:** that page's translation can come out wrong or odd. It can
  reach nothing: no files, no secrets, no network. The reader renders it as plain text.
- **Claude Code with tools:** serious. Hidden text could read `.env` and the database,
  run commands and send data out. Never do this. If `claude -p` is used: `--tools ""`,
  `--strict-mcp-config`, no session saved, its own empty HOME and a user that cannot
  read the app's files, as the WhatsApp watcher already runs it.

## What was checked

On random weights, the new engine gets the same input pieces and, decoding
greedily, writes the same tokens as the old one. In the app, translating peaked
about 300MB resident where torch needed 1.1GB. The real models could not be
downloaded where this was built, so their output and speed are unchecked.

Converting needs torch once; `scripts/setup-translation.sh` puts it in a
throwaway environment and removes it. The beam is 4.

On the box, ru and it failed to convert: their main branch holds only an old
`pytorch_model.bin`, which torch refuses. The script now takes the safetensors
copy from Hugging Face's conversion bot, which is what the torch version of the
app had been using without anyone noticing.

Sources, read 24 December 2026:
[Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing),
[`claude -p` and plans](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan),
[Max API credit](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans),
[Claude Code terms](https://code.claude.com/docs/en/legal-and-compliance),
[Azure price](https://azure.microsoft.com/en-us/pricing/details/translator/),
[Azure privacy](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/translator/data-privacy-security),
[Google price](https://cloud.google.com/products/translate/pricing),
[DeepL plans](https://support.deepl.com/hc/en-us/articles/360021200939-DeepL-API-plans).
