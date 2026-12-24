"""Sentence translation.

A dedicated translation model, not an LLM: smaller, faster, deterministic,
offline, and better at this one job. See `docs/decisions/0007-sentence-translation.md`.
The models are OPUS-MT, run by CTranslate2 rather than torch (`decisions/0027`).

Optional. Without `uv sync --extra translate` and `scripts/setup-translation.sh`
the reader simply says it has no translator, which is the right default anyway — a
translation always on hand means you stop reading the French.
"""

import sqlite3
from functools import cached_property

from .config import settings
from .nlp.languages import with_model

# What each pair was converted from, stored with every translation.
# scripts/setup-translation.sh converts these into data_dir/translation/.
MODELS = {
    ("fr", "en"): "Helsinki-NLP/opus-mt-fr-en",
    ("ru", "en"): "Helsinki-NLP/opus-mt-ru-en",
    ("it", "en"): "Helsinki-NLP/opus-mt-it-en",
}

# Marian is small; batching is what makes a page fast rather than a sentence at a time.
BATCH = 16
# What these models can attend to, in subword pieces.
MAX_PIECES = 512


class Unavailable(Exception):
    """No translator for this pair, or it isn't installed."""


class Translator:
    def __init__(self, source: str, target: str) -> None:
        self.source, self.target = source, target
        self.name = MODELS[(source, target)]

    @cached_property
    def _model(self):
        try:
            import ctranslate2
            import sentencepiece
        except ImportError as exc:
            raise Unavailable("uv sync --extra translate") from exc
        path = settings.data_dir / "translation" / f"{self.source}-{self.target}"
        if not (path / "model.bin").exists():
            raise Unavailable(f"./scripts/setup-translation.sh {self.source}")
        return (
            ctranslate2.Translator(str(path), device="cpu"),
            sentencepiece.SentencePieceProcessor(model_file=str(path / "source.spm")),
            sentencepiece.SentencePieceProcessor(model_file=str(path / "target.spm")),
        )

    def translate(self, sentences: list[str]) -> list[str]:
        if not sentences:
            return []
        return with_model(self, "_model", lambda loaded: self._run(*loaded, sentences))

    def _run(self, model, source, target, sentences: list[str]) -> list[str]:
        pieces = [
            # Marian expects the end marker, and keeps it when a sentence is cut short
            source.encode(sentence, out_type=str)[: MAX_PIECES - 1] + ["</s>"]
            for sentence in sentences
        ]
        results = model.translate_batch(
            pieces, max_batch_size=BATCH, beam_size=4, max_decoding_length=MAX_PIECES
        )
        return [target.decode(r.hypotheses[0]) for r in results]


_cache: dict[tuple[str, str], Translator] = {}


def get_translator(source: str, target: str = "en") -> Translator:
    key = (source, target)
    if key not in MODELS:
        raise Unavailable(f"no model for {source}->{target}")
    if key not in _cache:
        _cache[key] = Translator(source, target)
    return _cache[key]


def sentences_of(conn: sqlite3.Connection, lesson_id: int, lo: int, hi: int) -> dict[int, str]:
    """The text of each sentence in a token range, sliced out of the body.

    Sliced by offset, never rebuilt from tokens — the same rule the reader follows.
    """
    body = conn.execute("SELECT body FROM lesson WHERE id = ?", (lesson_id,)).fetchone()["body"]
    rows = conn.execute(
        "SELECT sent_id, MIN(char_start) AS a, MAX(char_end) AS b FROM token"
        " WHERE lesson_id = ? AND idx BETWEEN ? AND ? GROUP BY sent_id ORDER BY sent_id",
        (lesson_id, lo, hi),
    ).fetchall()
    return {r["sent_id"]: body[r["a"] : r["b"]].strip() for r in rows}


def glosses_for(
    conn: sqlite3.Connection, lesson_id: int, lang: str, lo: int, hi: int, target: str = "en"
) -> dict[int, str]:
    """Translations for a token range, translating and storing whatever is missing.

    Done on demand rather than at import: translation is off by default, and an
    import should not pay for a feature most lessons never use.
    """
    have = {
        r["sent_id"]: r["text"]
        for r in conn.execute(
            "SELECT sent_id, text FROM sentence_gloss WHERE lesson_id = ? AND target_lang = ?",
            (lesson_id, target),
        )
    }
    wanted = sentences_of(conn, lesson_id, lo, hi)
    missing = {k: v for k, v in wanted.items() if k not in have and v}
    if missing:
        translator = get_translator(lang, target)
        done = translator.translate(list(missing.values()))
        conn.executemany(
            "INSERT OR REPLACE INTO sentence_gloss"
            " (lesson_id, sent_id, target_lang, text, model) VALUES (?,?,?,?,?)",
            [
                (lesson_id, sent_id, target, text, translator.name)
                for sent_id, text in zip(missing, done, strict=True)
            ],
        )
        have.update(dict(zip(missing, done, strict=True)))
    return {k: have[k] for k in wanted if k in have}
