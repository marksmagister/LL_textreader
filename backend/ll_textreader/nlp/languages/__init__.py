"""Language adapters, found by module name.

A language is added by dropping `<code>.py` in here exposing `adapter()`. Nothing
else in the codebase should need to learn that it exists.
"""

import ctypes
import gc
import importlib
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import wraps
from typing import Any, Protocol

from ...models import AnalysedToken

# thinc, under spaCy, imports torch if it can, and none of the models here use it.
# That was 430 MB resident before a word had been read. Hide torch for this one
# import; translate.py still gets the real one when somebody asks for English.
# Done when this module is imported, at startup, so no request can be importing
# torch at the same moment.
if "torch" not in sys.modules:
    sys.modules["torch"] = None
    try:
        import spacy  # noqa: F401
    except ImportError:  # the nlp extra isn't installed
        pass
    finally:
        del sys.modules["torch"]

# One thread does all the model work. Requests arrive on any of forty, glibc keeps
# a separate pool of freed memory for each thread that has allocated, and every one
# grew to the size of a parse: 640 MB extra after a few hundred imports.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="models")

# Freed is not the same as returned: glibc held on to some 400 MB of finished
# parses. malloc_trim hands it back. Not there on macOS, where nothing needs it.
_trim = getattr(ctypes.CDLL(None), "malloc_trim", lambda _: 0)

# (owner, attribute) of the one model in memory. Only the worker thread touches it.
_held: tuple[object, str] | None = None


def with_model[T](owner: object, attr: str, work: Callable[[Any], T]) -> T:
    """Run `work` on `owner.<attr>`, a cached_property holding a model, and keep no
    other model loaded.

    The box has no room for three parsers and a translator: French with
    translation alone filled the service's cap, and a second language crashed it.
    The price is a few seconds of reloading after switching.
    """

    def run() -> T:
        global _held
        if _held is not None and _held[0] is not owner:
            _held[0].__dict__.pop(_held[1], None)
            _held = None
            gc.collect()  # spaCy's objects refer to each other
            _trim(0)
        _held = (owner, attr)
        try:
            return work(getattr(owner, attr))
        finally:
            _trim(0)

    return _worker.submit(run).result()


def on_parser_thread(analyse: Callable) -> Callable:
    """For a spaCy adapter's `analyse`: run it through `with_model`, and drop what
    it added to the vocabulary.

    spaCy otherwise keeps every new word it has ever seen, for as long as the
    process lives. A memory zone is not thread-safe, which one thread also solves.
    Nothing belonging to a Doc may outlive the call — the tokens returned are
    plain str.
    """

    @wraps(analyse)
    def wrapped(self, text: str) -> list[AnalysedToken]:
        def work(nlp) -> list[AnalysedToken]:  # loaded outside the zone, so it stays
            with nlp.memory_zone():
                return analyse(self, text)

        return with_model(self, "_nlp", work)

    return wrapped


class Adapter(Protocol):
    lang: str

    @property
    def pipeline_id(self) -> str:
        """e.g. "spacy/fr_core_news_md@3.8.0" — stamped onto every token stream."""

    def analyse(self, text: str) -> list[AnalysedToken]: ...


class UnknownLanguage(Exception):
    pass


_cache: dict[str, Adapter] = {}


def get_adapter(lang: str) -> Adapter:
    """The adapter for `lang`. The adapter is cached; its model comes and goes."""
    if lang not in _cache:
        try:
            module = importlib.import_module(f"{__name__}.{lang}")
        except ModuleNotFoundError as exc:
            raise UnknownLanguage(lang) from exc
        _cache[lang] = module.adapter()
    return _cache[lang]
