# 0028 — Palestinian Arabic reads from a word list, not a model

25 December 2026. Noah asked for a few easy Arabic texts to work on, which
overrides "Arabic is not in the pilot" for reading simple text.

The Arabic he learns is Palestinian. The available analysers are trained on
Modern Standard Arabic and would group dialect forms wrongly, which rule 7 says
is worse than not grouping them. So `nlp/languages/ar.py` groups only the forms
listed in `ar_words.tsv`, which covers the starter texts and carries their
glosses with transliteration (3 = ع, 7 = ح). No model, no dictionary download.

Not done, on purpose: clitic splitting, grammar labels, translation, and glosses
for pasted text. A pasted word outside the list is its own entry and has no
definition. `0002-arabic-pipeline.md` is still the plan if that stops being
enough.

Noah then asked for dialogues about first situations: saying you have just started
learning Arabic, getting to know someone. Texts 5–7 are those.
