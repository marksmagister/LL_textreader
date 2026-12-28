"""The lexicon: your status for one word."""

import unicodedata

from fastapi import APIRouter

from ..auth import CurrentUser, User
from ..config import settings
from ..counts import bucket, refresh, refresh_for_words
from ..db import connect
from ..limits import check_rate
from ..models import KNOWN, OverrideRequest, TermUpdate, TokenState, state_for
from ..nlp.languages import ar

router = APIRouter(prefix="/api/terms", tags=["terms"])


@router.put("", response_model=dict[str, str | int | None])
def set_term(req: TermUpdate, user: User = CurrentUser) -> dict[str, str | int | None]:
    """Set a word's status. Clicking a blue word lands here.

    The surface form you met it in is recorded too, so a word you know in a shape
    you've met renders plain, and in a shape you haven't renders lighter.
    """
    with connect() as conn:
        check_rate(conn, user.id, "term")
        was = conn.execute(
            "SELECT status FROM lemma_status WHERE user_id=? AND lang=? AND lemma=? AND pos=?",
            (user.id, req.lang, req.lemma, req.pos),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO lemma_status (user_id, lang, lemma, pos, status, note, context)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(user_id, lang, lemma, pos) DO UPDATE SET
                status = excluded.status,
                note = COALESCE(excluded.note, lemma_status.note),
                -- keep the sentence you first met it in
                context = COALESCE(lemma_status.context, excluded.context),
                updated_at = datetime('now')
            """,
            (user.id, req.lang, req.lemma, req.pos, req.status, req.note, req.context),
        )
        if req.surface:
            conn.execute(
                """
                INSERT INTO form_seen (user_id, lang, lemma, pos, surface)
                VALUES (?,?,?,?,?)
                ON CONFLICT(user_id, lang, lemma, pos, surface) DO UPDATE
                    SET "count" = form_seen."count" + 1
                """,
                (user.id, req.lang, req.lemma, req.pos, req.surface.casefold()),
            )
        # The lesson id comes from the request, so it is only used if it is yours;
        # otherwise this would write rows that point at another reader's lesson.
        owned = (
            req.lesson_id is not None
            and conn.execute(
                "SELECT 1 FROM lesson WHERE id = ? AND user_id = ?", (req.lesson_id, user.id)
            ).fetchone()
        )
        if owned and req.page is not None:
            # You met it here — that is why you are judging it. Crediting this
            # page again when you turn it would count one encounter as two.
            conn.execute(
                """
                INSERT OR IGNORE INTO exposure
                    (user_id, lang, lemma, pos, lesson_id, page)
                VALUES (?,?,?,?,?,?)
                """,
                (user.id, req.lang, req.lemma, req.pos, req.lesson_id, req.page),
            )
            # Judging a word is using the lesson, even if you never reach the end
            # of the page. "Last read" should mean the last time you did anything
            # here, not the last time you happened to turn a page.
            conn.execute(
                """
                INSERT INTO reading_progress (user_id, lesson_id, last_token, completed)
                VALUES (?,?,0,0)
                ON CONFLICT(user_id, lesson_id) DO UPDATE SET updated_at = datetime('now')
                """,
                (user.id, req.lesson_id),
            )
        # Only a change of bucket moves the library's counts. Rating a word you
        # are already learning, or a level rising on a page turn, does not.
        if bucket(was["status"] if was else None) != bucket(req.status):
            refresh_for_words(conn, user.id, req.lang, [(req.lemma, req.pos)])
        seen = req.status < KNOWN or bool(req.surface)

    state: TokenState = state_for(req.lemma, req.status, seen)
    return {"lemma": req.lemma, "pos": req.pos, "status": req.status, "state": state}


@router.put("/override", response_model=dict[str, str])
def set_override(req: OverrideRequest, user: User = CurrentUser) -> dict[str, str]:
    """Detach a surface form from the lemma the pipeline gave it.

    Without this, one bad model decision is unfixable and the colouring stops
    being trusted — which is the whole reason the table exists.
    """
    surface = req.surface.casefold()
    to_lemma = (req.to_lemma or surface).casefold()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO lemma_override (user_id, lang, surface, from_lemma, to_lemma, to_pos)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(user_id, lang, surface) DO UPDATE SET
                from_lemma = excluded.from_lemma,
                to_lemma = excluded.to_lemma,
                to_pos = excluded.to_pos,
                created_at = datetime('now')
            """,
            (user.id, req.lang, surface, req.from_lemma, to_lemma, req.to_pos),
        )
        # The surface now answers to a different word, so the lessons containing
        # it are counted against a different status.
        refresh_for_words(conn, user.id, req.lang, [(to_lemma, req.to_pos)])
        if req.from_lemma:
            refresh_for_words(conn, user.id, req.lang, [(req.from_lemma, req.to_pos)])
    return {"surface": surface, "lemma": to_lemma, "pos": req.to_pos}


@router.delete("/override", status_code=204)
def clear_override(lang: str, surface: str, user: User = CurrentUser) -> None:
    """Undo an override — the pipeline's answer applies again."""
    with connect() as conn:
        conn.execute(
            "DELETE FROM lemma_override WHERE user_id = ? AND lang = ? AND surface = ?",
            (user.id, lang, surface.casefold()),
        )
        ids = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT t.lesson_id FROM token t JOIN lesson l ON l.id = t.lesson_id"
                " WHERE l.user_id = ? AND l.lang = ? AND t.norm = ?",
                (user.id, lang, surface.casefold()),
            )
        ]
        refresh(conn, ids)


def course_forms() -> set[str] | None:
    if not (settings.data_dir / "ar-course.json").is_file():
        return None
    data = ar.course()
    # Older installs only recorded unambiguous rows and playable forms.
    forms = set(data.get("forms", [])) | set(data["clips"])
    for form, lemma, _, _ in data["rows"]:
        forms.update((ar.bare(form), ar.bare(lemma)))
    return forms


@router.post("/suggestions", status_code=204)
def suggest(lesson_id: int, idx: int, user: User = CurrentUser) -> None:
    forms = course_forms()
    if forms is None:
        return
    with connect() as conn:
        token = conn.execute(
            "SELECT surface,lemma FROM token JOIN lesson ON lesson.id=token.lesson_id "
            "WHERE lesson_id=? AND idx=? AND user_id=? AND lang='ar' AND lemma IS NOT NULL",
            (lesson_id, idx, user.id),
        ).fetchone()
        if not token:
            return
        word = ar.bare(token["surface"])
        if (
            word.isalpha()
            and all("ARABIC" in unicodedata.name(c, "") for c in word)
            and word not in forms
            and ar.bare(token["lemma"]) not in forms
        ):
            conn.execute(
                "INSERT OR IGNORE INTO course_suggestion(user_id,word) VALUES (?,?)",
                (user.id, word),
            )


@router.get("/suggestions")
def suggestions(user: User = CurrentUser) -> list[str] | None:
    forms = course_forms()
    if forms is None:
        return None
    with connect() as conn:
        return [
            r[0]
            for r in conn.execute(
                "SELECT word FROM course_suggestion WHERE user_id=? AND dismissed=0 ORDER BY word",
                (user.id,),
            )
            if r[0] not in forms
        ]


@router.delete("/suggestions", status_code=204)
def dismiss(word: str, user: User = CurrentUser) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE course_suggestion SET dismissed=1 WHERE user_id=? AND word=?", (user.id, word)
        )
