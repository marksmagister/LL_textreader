"""Conservative cleanup for Arabic course suggestions only."""

import unicodedata


def candidate(surface: str, lemma: str, pos: str, forms: set[str]) -> str | None:
    """Inputs have already been stripped of vowel marks."""
    if pos == "PROPN" or surface in forms or lemma in forms:
        return None
    if not surface.isalpha() or any("ARABIC" not in unicodedata.name(c, "") for c in surface):
        return None

    # Trust a dictionary entry, including words like اليوم that keep the article.
    if pos != "X" or lemma != surface:
        return (
            lemma
            if lemma.isalpha() and all("ARABIC" in unicodedata.name(c, "") for c in lemma)
            else None
        )

    # A lone و or ب could be part of the stem. Require an article and
    # leave at least three letters. Never peel a second prefix.
    for prefix in ("وال", "فال", "بال", "كال", "عال", "لل", "ال"):
        if surface.startswith(prefix) and len(surface) >= len(prefix) + 3:
            stem = surface[len(prefix) :]
            if stem in forms or "ال" + stem in forms:
                return None
            return stem
    return surface
