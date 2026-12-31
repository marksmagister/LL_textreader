# Course linking: where it stands

31 December 2026. Restored on `claude/project-thread-etv6zm`, unmerged and
undeployed. Russian answer import and private library links are on the same
branch (see `decisions/0031`). The wrapper and deploy notes below cover Arabic.

## Built

- `scripts/update-course-words.sh`: re-import course meanings and recordings
  in one command (`decisions/0029`).
- Answered course words become "learning" in the reader, only where no status
  exists, with undo (`decisions/0030`). Nothing happens until the import is run
  with `COURSE_WORDS_USER` set.
- Tapped words the course lacks collect under Vocabulary, to tick and export.
  This starts as soon as the code is deployed and a course file is installed.

The course is never written to, and no schedule changes.

## Rough edges

- Suggestions are listed as written, so "and the telescope" keeps its "and
  the". Names can appear too.
- Taps count only for clicks and touches, not keyboard movement.
- The export is a plain text file; adding the words to the course is manual.

## Not tested

- `update-course-words.sh` has never run on the server.
- The list and recordings were tried on a phone-sized desktop browser against
  a copy of the data from 25 December, not on a real phone or the live site.
- The answered-words pass added 82 words on that copy and undo restored it.
  Live numbers will differ.

## Deploy

On the server, from the admin account. Check the reader user ID (1 on the
25 December copy).

```sh
sudo -u llt -H /opt/ll-textreader/scripts/deploy.sh
COURSE_WORDS_USER=1 /opt/ll-textreader/scripts/update-course-words.sh
```

The second command prints how many words it added and a batch ID.

## Undo

Remove the added words (only those not edited since):

```sh
sudo systemd-run --pipe --wait -p User=llt \
  -p EnvironmentFile=/opt/ll-textreader/.env \
  -p WorkingDirectory=/opt/ll-textreader \
  /opt/ll-textreader/.venv/bin/python scripts/import-course-words.py \
  --user 1 --undo BATCH
```

Go back to the previous code (the new tables can stay):

```sh
sudo -u llt -H bash -c 'cd /opt/ll-textreader && git reset --hard f57a6df &&
  PATH="$HOME/.local/bin:$PATH" &&
  uv sync --extra nlp --extra translate --no-dev &&
  ./scripts/setup-models.sh &&
  npm --prefix frontend ci && npm --prefix frontend run build'
sudo systemctl restart ll-textreader
```

## Related, separate

A draft for one shared login for both apps is on branch
`claude/one-login-draft` of the private ops repo, in `apply/30-one-login/`.
It is unmerged and switched off.
