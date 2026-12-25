"""Dictionary lookup: what a word means."""

from typing import cast

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..auth import CurrentUser, User
from ..config import settings
from ..db import connect
from ..dictionary import lookup
from ..nlp.languages import ar, get_adapter

router = APIRouter(prefix="/api/dictionary", tags=["dictionary"])


@router.get("")
def define(lang: str, lemma: str, pos: str | None = None) -> list[dict]:
    with connect() as conn:
        return lookup(conn, lang, lemma, pos)


@router.get("/ar/clip")
def pronunciation(surface: str, user: User = CurrentUser) -> dict | None:
    match = clip(surface)
    return {"spoken": match[1]} if match else None


@router.get("/ar/audio")
def audio(surface: str, user: User = CurrentUser) -> FileResponse:
    match = clip(surface)
    if not match:
        raise HTTPException(404)
    return FileResponse(match[0], media_type="audio/mpeg")


def clip(surface: str):
    adapter = cast(ar.ArabicAdapter, get_adapter("ar"))
    match = adapter.clips.get(ar.bare(surface))
    if match:
        name, spoken = match
        path = settings.data_dir / "ar-audio" / f"{name}.mp3"
        if path.is_file():
            return path, spoken
    return None
