"""What made the process big: every word ever parsed, and every model at once."""

import pytest

from ll_textreader.nlp.languages import get_adapter, with_model
from ll_textreader.translate import Translator


@pytest.mark.parametrize("lang", ["fr", "ru", "it"])
def test_words_are_forgotten_after_parsing(lang):
    pytest.importorskip(f"{lang}_core_news_md", reason=f"run scripts/setup-models.sh {lang}")
    adapter = get_adapter(lang)
    adapter.analyse("a")
    before = len(adapter._nlp.vocab.strings)
    tokens = adapter.analyse("Zzyzxq brouzoufe qwertuivant.")
    assert len(adapter._nlp.vocab.strings) == before
    assert tokens[0].surface == "Zzyzxq"  # and what came out is still readable


def test_only_one_model_is_kept():
    pytest.importorskip("fr_core_news_md", reason="run scripts/setup-models.sh fr")
    pytest.importorskip("it_core_news_md", reason="run scripts/setup-models.sh it")
    fr, it = get_adapter("fr"), get_adapter("it")
    fr.analyse("Il marchait.")
    it.analyse("Camminava.")
    assert "_nlp" not in fr.__dict__
    assert fr.pipeline_id and "_nlp" not in fr.__dict__  # asking does not load it
    assert fr.analyse("Il marchait.")[1].lemma == "marcher"  # and it comes back
    assert "_nlp" not in it.__dict__

    translator = Translator("fr", "en")
    translator.__dict__["_model"] = "450MB"  # stands in for the real one
    with_model(translator, "_model", lambda model: None)
    assert "_nlp" not in fr.__dict__
    fr.analyse("Il marchait.")
    assert "_model" not in translator.__dict__
