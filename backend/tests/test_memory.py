"""What made the process big: torch for nothing, and every word ever parsed."""

import subprocess
import sys
from pathlib import Path

import pytest

from ll_textreader.nlp.languages import get_adapter


def test_loading_a_language_does_not_load_torch():
    pytest.importorskip("fr_core_news_md", reason="run scripts/setup-models.sh fr")
    # a fresh process: this one may have torch loaded by another test
    code = (
        "import sys; from ll_textreader.nlp.languages import get_adapter;"
        "get_adapter('fr').analyse('Il marchait.'); sys.exit('torch' in sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True, cwd=Path(__file__).parents[1])


@pytest.mark.parametrize("lang", ["fr", "ru", "it"])
def test_words_are_forgotten_after_parsing(lang):
    pytest.importorskip(f"{lang}_core_news_md", reason=f"run scripts/setup-models.sh {lang}")
    adapter = get_adapter(lang)
    adapter.analyse("a")
    before = len(adapter._nlp.vocab.strings)
    tokens = adapter.analyse("Zzyzxq brouzoufe qwertuivant.")
    assert len(adapter._nlp.vocab.strings) == before
    assert tokens[0].surface == "Zzyzxq"  # and what came out is still readable
