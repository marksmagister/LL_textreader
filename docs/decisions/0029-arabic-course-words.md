# 0029 — Import Palestinian course words and existing recordings

25 December 2026. Noah wants to hear words that already have recordings.
Keep the source course read-only. The generated list and recordings stay in
the reader's ignored data directory because this repository is public.

After new Arabic lessons, run this on the server from an account with
read access to the course and passwordless sudo.

```sh
/opt/ll-textreader/scripts/update-course-words.sh
```

Pass the course directory as an argument to override the default.
The script stages a private copy, backs up the database in
`backups/course-import/`, imports as `llt`, restarts the reader and checks
its health.

The command copies word clips to `ar-audio/`, replaces `ar-course.json`,
reloads Arabic hints and calls the plain text importer's reprocessor for
stale Arabic lessons. The restart refreshes the cached adapter.

Hand rows keep their keys and glosses so saved words still work. Course
forms come from headwords and tagged sentence tokens. Only feminine nouns
and adjectives ending in ة share their parent's lemma. Two course IDs
for one unvowelled spelling leave the hand list in charge.

Recordings follow the clicked spelling even when two forms share a lemma.
A unique headword (including either verb half) wins. Otherwise sentence
tags and hand lemmas must agree on one ID. Show the recorded headword
when it differs. A phrase recording would mislead someone clicking one
word, so skip phrases. Never infer prefixes or synthesize missing audio.
