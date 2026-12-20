# Tokenizer measurements

Measured with `python3 cleanup/measure.py` (tokenizers 0.22.2) before any token experiment.

moldovan-texts-to-read.md: 136 texts, 1713 words (468 Cyrillic, 1245 Latin)

| Tokenizer | Tokens per word | Per Cyrillic word | Per Latin word | Text restored exactly |
|---|---|---|---|---|
| BGE-M3 | 1.48 | 1.43 | 1.18 | 136/136 |
| GLiNER2.5-multi-Decide | 1.84 | 1.76 | 1.59 | 136/136 |
| Whisper large-v3-turbo | 2.00 | 2.00 | 1.64 | 136/136 |

Tokens per word counts every token, punctuation included. The per-word columns encode each
word alone, after a space.

`normalize()` leaves these texts unchanged (they already use Cyrillic for Russian words), so the
numbers say nothing about the effect of cleanup. Plan 3's starting table has 1.48 for BGE-M3, as
here; its other figures differ by up to 0.05. It does not say which Whisper tokenizer or counting
method it used.

# Effect of cleanup on routing

**With our new decision model** (same test, cleanup switched on or off): Latin letters 85.2% -> **91.3%**, our own spelling 93.9% in both cases, 40 real messages 31 in both cases. The same department for both spellings: 87% -> 93%.

**With the first router**, measured on 20 December 2026. The router was trained twice, with and without `normalize()`, and scored on
the 115 bank phrases. No phrase is scored by a router that trained on it or on a near copy. Averages of five shuffles.

| Text | Without cleanup | With cleanup |
|---|---|---|
| Our spelling (Russian words in Cyrillic) | 82.6% | 83.0% |
| Russian words typed in Latin letters, no diacritics | 73.9% | **79.7%** |
| Same department for both spellings | 86% | **96%** |
| 40 real messages, shipped router | 29 of 40 | 29 of 40 |

- The gain on Latin letters is 5.7 points (95% range 0.8 to 10.8).
- It is flattering: `words.csv` was made from the Russian words in these same phrases.
- Only 5 of the 40 real messages contain a word from the list. People wrote `cvaritra`, `hozeain`, `zarobotsi`.
- On 480 plain Romanian messages, `normalize()` changed nothing, as intended.
- The `servicii.gov.md` comparison from plan 3 has still not been done.

| Tokens for the 136 texts | Cyrillic, no diacritics | Latin letters | Latin letters after cleanup |
|---|---|---|---|
| BGE-M3 | 2,467 | 2,791 | 2,594 |
| Whisper | 3,217 | 3,460 | 3,287 |
