# Handoff: story audio, 28 December 2026

Unfinished, parked for a later run. On branch `claude/project-thread-5pvcyp`,
not merged and not deployed. Don't merge or deploy without the maintainer's go.

## Goal

Arabic stories have audio and a good player: you can actually play it, and the
text follows along word by word, or at least sentence by sentence.

Shadowing is **not** wanted as a feature of its own (maintainer, 28 December,
after the first build). Story audio and a good player are.

## Built (commit ba98f73)

- One MP3 per sentence, named by a hash of its text; owner-only API routes.
  How to list missing sentences and add files: `decisions/0030-story-audio.md`.
- `frontend/src/StoryPlayer.tsx`: play the story, pick, replay or skip a
  sentence, highlight the current one across pages. Lessons with no audio look
  as before.

## Missing

- Remove the shadow mode (button, pause after each sentence, its strings and
  tests, and the mentions in `status.md` and decision 0030).
- Make the player good. It takes about a third of a phone screen and stays
  pinned at the top. Make it compact, with one clear play/pause.
- Word-by-word following, if cheap. It needs word timings that nothing records
  yet; sentence highlighting is the accepted fallback.
- Recordings. Generating them spends paid voice credits, so ask first.
- A try on a real phone, including with the screen locked.

## Check

`./scripts/check.sh`, backend tests, `ruff`, frontend tests and build. At
ba98f73: 271 backend tests passed (7 skipped), 41 frontend tests, build and ruff
clean. Then open an Arabic lesson at phone width with fake MP3s in the listed
paths, and once without any.
