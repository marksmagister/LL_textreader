"""Language adapters, found by module name.

A language is added by dropping `<code>.py` in here exposing `adapter()`. Nothing
else in the codebase should need to learn that it exists.
"""

import ctypes
import importlib
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import wraps
from typing import Protocol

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

# One thread does all the parsing. Requests arrive on any of forty, glibc keeps a
# separate pool of freed memory for each thread that has allocated, and every one
# grew to the size of a parse: 640 MB extra after a few hundred imports.
_parser = ThreadPoolExecutor(max_workers=1, thread_name_prefix="parser")


# Freed is not the same as returned: glibc held on to some 400 MB of finished
# parses. malloc_trim hands it back. Not there on macOS, where nothing needs it.
_trim = getattr(ctypes.CDLL(None), "malloc_trim", lambda _: 0)


def on_parser_thread(analyse: Callable) -> Callable:
    """For a spaCy adapter's `analyse`: run it on the parser thread, and drop what
    it added to the vocabulary.

    spaCy otherwise keeps every new word it has ever seen, for as long as the
    process lives. A memory zone is not thread-safe, which one thread also solves.
    Nothing belonging to a Doc may outlive the call — the tokens returned are
    plain str.
    """

    @wraps(analyse)
    def wrapped(self, text: str) -> list[AnalysedToken]:
        def run() -> list[AnalysedToken]:
            nlp = self._nlp  # loaded outside the zone, so the model itself stays
            try:
                with nlp.memory_zone():
                    return analyse(self, text)
            finally:
                _trim(0)

        return _parser.submit(run).result()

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
    """Load (once) the adapter for `lang`. Models are heavy; this caches them."""
    if lang not in _cache:
        try:
            module = importlib.import_module(f"{__name__}.{lang}")
        except ModuleNotFoundError as exc:
            raise UnknownLanguage(lang) from exc
        _cache[lang] = module.adapter()
    return _cache[lang]
