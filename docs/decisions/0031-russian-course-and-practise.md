# 0031 — Russian answers and Practise

31 December 2026. Reuse the Arabic event rules and undo batches. For each
answered Russian ID, take every distinct lemma and POS the reader finds
inside its marked spans across course sentences. Context can change the
analysis. Skip IDs without a sentence example.

Run `scripts/import-course-words.py COURSE --events LOG --user ID --dry-run`
with the reader's Python. Omit `--dry-run` to seed missing statuses at 1.
Use `--user ID --undo BATCH` to remove untouched seeds. Russian installs
no files. Missing course metadata still means Arabic for the shell wrapper.

Set `LL_TEXTREADER_PRACTISE` privately to comma-separated `lang=URL` pairs.
Every signed-in reader can see these links. The library opens the selected
language's course in the same tab without sending a referrer.
