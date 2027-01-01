# 0031 — Arabic story audio, 28 December 2026

One MP3 per sentence lets the same recording serve continuous listening
and replay. Use the existing sentence ids and slice the original body from
the first token start through the last token end, including punctuation.
Hash those exact UTF-8 bytes with SHA-256. Edits invalidate changed lines,
and a repeated sentence in the same lesson needs recording only once. Lines
without any Arabic letter (an English title, a number) are not listed.

## Adding recordings

While signed in as the owner, open `/api/lessons/42/audio` (replace 42
with the lesson id). A generator can GET that same JSON with the owner's
session. Filter for `available == false`, deduplicate by `file`, and voice
`text`. Write each MP3 under the configured data directory at the returned
relative path, creating directories as needed.

    data/story-audio/<account>/<lesson id>/<lowercase hex digest>.mp3

Use the returned account folder verbatim. It includes a hash of the account
identity because SQLite can reuse numeric ids. Unlike course word recordings,
even identical private imports have separate files. Never expose this tree
through static hosting. The API checks ownership and computes the current
path on every request. Remove orphaned files manually after deletion.

Reopen the lesson to discover files. No database update or restart is needed.
Partial stories skip missing clips. With none, the player renders nothing.

One native audio element stays mounted across pages. Story playback advances
on the ended event, so listening can continue with the screen locked where
the browser permits.

Optionally save the unmodified ElevenLabs alignment beside each MP3 with the
same stem and a `.json` extension. Its parallel arrays are `characters`,
`character_start_times_seconds` and `character_end_times_seconds`. Times
are relative to the clip. Match the exact sentence including punctuation,
spaces and Arabic vowel marks. The reader maps offsets to whole word spans
and follows the audio clock. Missing, invalid or mismatched timing leaves
the sentence highlighted instead. Timing never controls advancement.
