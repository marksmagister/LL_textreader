"""Russian: spaCy, POS-tagged lemmas.

Runs at import, never at render (CLAUDE.md rule 1).

Measured before it was trusted, the way French was — sixteen sentences of A2-B1
Russian, in `tests/test_russian.py`, and the numbers are in
`docs/decisions/0021-russian-and-italian-measured.md`. The prediction in 0012 was
that aspect would be the risk; it scored 11/11 and case 12/12. The three things
that were actually wrong are the rules below.

The third of them, ё, the table did not catch: it was found by opening a starter
text and pressing Tab, which is the ratio `docs/status.md` keeps noting.
"""

from functools import cached_property
from importlib.metadata import version

from ...models import AnalysedToken
from . import on_parser_thread

MODEL = "ru_core_news_md"

# Bumped when the rules below change, so pipeline_id tells you which stored token
# streams are stale and need reprocessing (CLAUDE.md rule 6). 2 added the ё rule,
# which the sixteen-sentence table had missed and one page of real reading found.
RULES = 2

# ------------------------------------------------------------------ person
#
# ru_core_news_md writes Person=First/Second/Third where every other model in the
# project writes Person=1/2/3. Nothing is wrong with either, but the reader has
# one table for all languages, so a Russian verb would have shown no person at
# all — silently, which is the worst way for it to fail.
PERSON = {"First": "1", "Second": "2", "Third": "3"}

# --------------------------------------------------------------- pronouns
#
# The oblique personal pronouns come back unlemmatised: `меня`, `мне` and `мной`
# are their own lemmas, so `я` splits into four vocabulary entries and the most
# frequent words in the language are the ones the lexicon counts worst. (The
# model does lemmatise them when it reads them as possessive determiners —
# `Его книга` gives `он` — so this is a gap rather than a disagreement.)
#
# Mapping them onto the nominative is what makes the design work here: mark `я`
# known and `меня` becomes a *novel form* — you know the word, not this shape of
# it — which is exactly the distinction CLAUDE.md calls the point of the whole
# thing. These are closed-class facts of Russian, not a guess about a model's
# confidence, so rule 7 does not apply.
#
# Masculine and neuter share their oblique forms, and UD resolves them onto `он`;
# this follows that rather than inventing a convention.
PRONOUN_LEMMAS = {
    "меня": "я", "мне": "я", "мной": "я", "мною": "я",
    "тебя": "ты", "тебе": "ты", "тобой": "ты", "тобою": "ты",
    "его": "он", "него": "он", "ему": "он", "нему": "он", "нём": "он", "нем": "он",
    "её": "она", "неё": "она", "ее": "она", "нее": "она",
    "ей": "она", "ней": "она", "ею": "она", "нею": "она",
    "нас": "мы", "нам": "мы", "нами": "мы",
    "вас": "вы", "вам": "вы", "вами": "вы",
    "их": "они", "них": "они", "ими": "они", "ними": "они",
    "себе": "себя", "собой": "себя", "собою": "себя",
}  # fmt: skip

# `им` and `ним` are он in the singular and они in the plural. The tagger's
# Number scored 11/12 on the measurement, and it is the only thing that can tell
# them apart, so it is what decides.
PRONOUNS_BY_NUMBER = {
    "им": {"Sing": "он", "Plur": "они"},
    "ним": {"Sing": "он", "Plur": "они"},
}


# -------------------------------------------------------------------- ё
#
# Russian is normally written with ё spelled е, and the model was trained that
# way, so a word that *does* carry its ё can fall out of vocabulary altogether:
#
#     живёт -> живёт  VERB   Tense=Past        живет -> жить  VERB  Tense=Pres
#     пьёт  -> пьёт   NOUN                     пьет  -> пить  VERB  Tense=Pres
#
# Five of eight common verbs failed this way, and the failure takes the part of
# speech with it — which matters more than the tense, because POS is part of the
# key (CLAUDE.md rule 3).
#
# 0012 decided **not to fold ё into е**, because that would merge всё with все,
# and it is right: `norm` is untouched here, so those stay two entries and the
# text keeps every ё exactly as written. What this does instead is read the
# de-ёed word a second time, and take that reading **only if it comes back a
# verb** — the same shape, and the same safety argument, as the French rule for
# a capitalised word opening a sentence. `всё`, `ещё` and `её` are not verbs in
# any reading, so they are never touched.
YO = str.maketrans("ёЁ", "еЕ")


def refine_morph(morph: str) -> str:
    """Person=Third -> Person=3, and nothing else. The rest measured clean."""
    if "Person=" not in morph:
        return morph
    feats = dict(p.split("=", 1) for p in morph.split("|") if "=" in p)
    feats["Person"] = PERSON.get(feats["Person"], feats["Person"])
    return "|".join(f"{k}={v}" for k, v in sorted(feats.items()))


def pronoun_lemma(norm: str, morph: str) -> str | None:
    """The nominative this oblique pronoun belongs to, or None if it isn't one."""
    if norm in PRONOUNS_BY_NUMBER:
        feats = dict(p.split("=", 1) for p in morph.split("|") if "=" in p)
        # No Number, no answer: guessing which of two words this is would be
        # worse than leaving the form to stand for itself (CLAUDE.md rule 7).
        return PRONOUNS_BY_NUMBER[norm].get(feats.get("Number", ""))
    return PRONOUN_LEMMAS.get(norm)


class RussianAdapter:
    lang = "ru"

    def __init__(self) -> None:
        self._yo_cache: dict[str, tuple[str, str, str] | None] = {}

    @cached_property
    def _nlp(self):
        import spacy

        return spacy.load(MODEL, exclude=["ner"])  # entities cost time, buy nothing here

    @property
    def pipeline_id(self) -> str:
        return f"spacy/{MODEL}@{version(MODEL)}+rules{RULES}"

    def _without_yo(self, word: str) -> tuple[str, str, str] | None:
        """Read the word again with ё spelled е. A verb reading here beats a
        word the lemmatiser could not place; anything else is left alone.

        Cached, because a page has a handful of these and the same ones recur.
        """
        if word in self._yo_cache:
            return self._yo_cache[word]
        doc = self._nlp(word.translate(YO))
        got = None
        if len(doc) == 1 and doc[0].pos_ in ("VERB", "AUX"):
            got = (doc[0].lemma_.casefold(), doc[0].pos_, refine_morph(str(doc[0].morph)))
        self._yo_cache[word] = got
        return got

    @on_parser_thread
    def analyse(self, text: str) -> list[AnalysedToken]:
        doc = self._nlp(text)
        sent_of = {}
        for sent_id, sent in enumerate(doc.sents):
            for tok in sent:
                sent_of[tok.i] = sent_id

        out: list[AnalysedToken] = []
        for i, tok in enumerate(doc):
            if tok.is_space:
                continue
            norm = tok.text.casefold()
            lexical = any(c.isalpha() for c in tok.text)
            lemma, pos, morph = None, None, ""
            if lexical:
                lemma, pos = tok.lemma_.casefold(), tok.pos_
                morph = refine_morph(str(tok.morph))
                # Fall back to the surface form where the tagger admits defeat
                # (CLAUDE.md rule 7). spaCy gives no per-token score, so POS "X"
                # is the only honest signal there is.
                if pos == "X":
                    lemma, pos = norm, "X"
                # A lemma identical to the word is this lemmatiser saying it has
                # nothing to offer; with a ё in the word, that is usually why.
                elif "ё" in norm and lemma == norm and (second := self._without_yo(norm)):
                    lemma, pos, morph = second
                elif pos == "PRON":
                    lemma = pronoun_lemma(norm, morph) or lemma
            out.append(
                AnalysedToken(
                    idx=len(out),
                    surface=tok.text,
                    norm=norm,
                    lemma=lemma,
                    pos=pos,
                    char_start=tok.idx,
                    char_end=tok.idx + len(tok.text),
                    sent_id=sent_of.get(i, 0),
                    morph=morph,
                )
            )
        return out


def adapter() -> RussianAdapter:
    return RussianAdapter()
