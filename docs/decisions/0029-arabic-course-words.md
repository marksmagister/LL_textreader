# 0029 — Import Palestinian course words and existing recordings

25 December 2026. Noah wants to hear words that already have recordings.
Keep the source course read-only. The generated list and recordings stay in
the reader's ignored data directory because this repository is public.

From the reader checkout, as `llt` with the service's environment, run

```sh
.venv/bin/python scripts/import-course-words.py /path/to/courses/arabic
```

The live directory or a readable copy works. Repeat after new lessons.
The command copies word clips to `ar-audio/`, replaces `ar-course.json`,
reloads Arabic hints and calls the plain text importer's reprocessor for
stale Arabic lessons. Restart the reader to refresh its cached adapter.

Hand rows keep their keys and glosses so saved words still work. Course
forms come from headwords and tagged sentence tokens. Only feminine nouns
and adjectives ending in ة share their parent's lemma. Two course IDs
for one unvowelled spelling leave the hand list in charge.

Recordings follow the clicked spelling even when two forms share a lemma.
A unique headword (including either verb half) wins. Otherwise sentence
tags and hand lemmas must agree on one ID. Show the recorded headword
when it differs. A phrase recording would mislead someone clicking one
word, so skip phrases. Never infer prefixes or synthesize missing audio.
