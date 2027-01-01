# 0030 — Arabic answers and suggestions

28 December 2026. Only recall in the course changes a schedule. The reader
opens the course and event log for reading only. Keep both and the generated
data outside version control.

## Bring answered words into the reader

Run with the reader's environment. Repeat the 0029 install to include a
membership list covering hand-list overlaps, ambiguous spellings and missing
audio. Restart the reader after installing. The separate answer pass takes
one learner's JSONL log and their numeric reader user ID.

```sh
.venv/bin/python scripts/import-course-words.py "$COURSE"
.venv/bin/python scripts/import-course-words.py "$COURSE" --events "$LOG" --user "$ID" --dry-run
.venv/bin/python scripts/import-course-words.py "$COURSE" --events "$LOG" --user "$ID"
```

The vocabulary review records a sentence event even for a single word.
Follow vocab.js for replacement chains and explicit grading. Take the focus
and explicit missed or hard marks on targeted reviews, all logged words on
untargeted reviews. Only fall back to the w: item or tagged sentence tokens
when the word list is absent. Skip unknown IDs and phrases. Showing,
skipping and seeding a card supply no answer.

Insert missing Arabic lemma/POS pairs at 1. Keep every existing status.
Vocabulary totals read these rows directly. Refresh lesson counts on insert
and undo. Create no form, exposure or reading progress records.

Save the printed batch ID. Preview undo with the command below and remove
--dry-run to apply it. Updates retire undo eligibility and deletes cascade,
even if the same key is later recreated. A future import can add missing
rows again. Regrading in the course never deletes reader data.

```sh
.venv/bin/python scripts/import-course-words.py --user "$ID" --undo "$BATCH" --dry-run
```

On the server both passes are one command, using the script from 0029:

```sh
COURSE_WORDS_USER="$ID" /opt/ll-textreader/scripts/update-course-words.sh
```

## Pick suggestions

A tap or keyboard selection identifies a token in the reader's own Arabic lesson.
Skip tagged names and course matches. Store the unvowelled lemma or, for
unknown words, the spelling after conservative article removal. Check the
cleaned form against the course before saving it once per user. Recheck spellings when listing. Without the file the
reader collects and displays nothing. In Arabic vocabulary, tick words to
download a plain text list. Dismissal persists across taps. Any subsequent
course editing is manual.
