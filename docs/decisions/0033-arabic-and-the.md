# 0033 — "And" and "the" belong to the word behind them

1 January 2027. البيت and والمدرسة showed as brand new words beside a known بيت.
A written word that is و, an article form (ال، وال، عال، بال، لل …) or both, in
front of a **listed** word, is now a form of that word: dashed if not yet met,
never blue. This narrows 0028's "no clitic splitting": still one token, and
nothing is guessed about unlisted words.

Limits, because guessing is worse (rule 7): an article only goes on a noun,
adjective or number, and a bare و needs three letters behind it. Endings such as
"my" and "her" are not touched.

Stored texts need reprocessing after deploy:
`python -m ll_textreader.importers.plain_text` (try `--dry-run` first). A mark made
earlier on the whole word is copied to the dictionary word, and the old entry stays
in the vocabulary list.
