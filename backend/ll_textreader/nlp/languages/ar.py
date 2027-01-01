"""Palestinian Arabic: a hand-written word list, no model.

Arabic analysers are trained on Modern Standard Arabic and guess badly at
Palestinian, so only forms in the hand or imported course lists are grouped under a
dictionary word. Anything else is its own entry (CLAUDE.md rule 7). The list is
ours, written for the starter texts; add rows to cover more, then bump VERSION
and reprocess. See docs/decisions/0028.

Clitics are not split off: the whole written word is one token. But "and", "the"
and "to the" are a closed class, so a word that is one of those plus a listed word
counts as a form of that word (decisions/0033). Nothing else is guessed.
"""

import hashlib
import json
import re
from pathlib import Path

from ...config import settings
from ...models import AnalysedToken

VERSION = 3
WORDS = Path(__file__).with_name("ar_words.tsv")
MARKS = re.compile("[\u0640\u064b-\u065f\u0670]")  # tatweel and vowel marks
# A word (letters with their marks), a run of digits, or one other character.
TOKEN = re.compile(r"(?:[^\W\d_]|[\u064b-\u065f\u0670])+|\d+|[^\w\s]")
# "the", alone or behind and / in / like / to / this. Longest first.
ARTICLES = ("وعال", "وبال", "وهال", "عال", "بال", "فال", "كال", "هال", "وال", "ولل", "لل", "ال")
TAKES_ARTICLE = {"NOUN", "ADJ", "NUM"}


def bare(word: str) -> str:
    """Without vowel marks, so a form matches however fully it is vowelled."""
    return MARKS.sub("", word)


def hand_rows() -> list[list[str]]:
    """(form, lemma, pos, gloss). The gloss sits on one row per lemma."""
    lines = WORDS.read_text(encoding="utf-8").splitlines()
    return [(line.split("\t") + [""])[:4] for line in lines if line and line[0] != "#"]


def course() -> dict:
    path = settings.data_dir / "ar-course.json"
    return json.loads(path.read_text()) if path.exists() else {"rows": [], "clips": {}}


class ArabicAdapter:
    lang = "ar"

    def __init__(self):
        data = course()
        self.pipeline_id = (
            f"table/ar@{VERSION}-" + hashlib.sha256(json.dumps(data).encode()).hexdigest()[:16]
        )
        self.forms = {
            bare(form): (lemma, pos) for form, lemma, pos, _ in data["rows"] + hand_rows()
        }
        self.clips = data["clips"]

    def lookup(self, norm: str) -> tuple[str, str]:
        """(lemma, pos): as listed, else a listed word with "and" or "the" on it."""
        if found := self.forms.get(norm):
            return found
        for article in ARTICLES:
            base = self.forms.get(norm.removeprefix(article))
            # only what can carry an article, or الما (water) reads as ما (what)
            if norm.startswith(article) and base and base[1] in TAKES_ARTICLE:
                return base
        rest = norm.removeprefix("و")
        # three letters at least: ولا and ورا are words of their own
        if rest != norm and len(rest) >= 3 and rest in self.forms:
            return self.forms[rest]
        return norm, "X"

    def analyse(self, text: str) -> list[AnalysedToken]:
        out: list[AnalysedToken] = []
        sent, end = 0, 0
        ended = False
        for m in TOKEN.finditer(text):
            surface = m.group()
            if out and (ended or "\n" in text[end : m.start()]) and surface not in ".!؟":
                sent, ended = sent + 1, False
            norm = bare(surface)
            lemma, pos = None, None
            if any(c.isalpha() for c in surface):
                lemma, pos = self.lookup(norm)
            out.append(
                AnalysedToken(
                    idx=len(out),
                    surface=surface,
                    norm=norm,
                    lemma=lemma,
                    pos=pos,
                    char_start=m.start(),
                    char_end=m.end(),
                    sent_id=sent,
                )
            )
            end = m.end()
            ended = ended or surface in ".!?؟"
        return out


def adapter() -> ArabicAdapter:
    return ArabicAdapter()


def load_glosses() -> int:
    """Put the list's glosses in the `hint` table. Safe to repeat."""
    from ...db import connect, init_db

    found = [
        ("ar", "en", lemma, pos, gloss)
        for _, lemma, pos, gloss in course()["rows"] + hand_rows()
        if gloss
    ]
    init_db()
    with connect() as conn:
        conn.execute("DELETE FROM hint WHERE lang = 'ar' AND source = 'course'")
        conn.executemany(
            "INSERT INTO hint (lang, target_lang, lemma, pos, gloss, rank, source)"
            " VALUES (?,?,?,?,?,0,'course')",
            found,
        )
    return len(found)


if __name__ == "__main__":
    print(f"loaded {load_glosses()} Arabic glosses")
