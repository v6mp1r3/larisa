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
