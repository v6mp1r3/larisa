# Speech model comparison, before any training

Measured on 19 December 2026 on a MacBook with M1 Pro, offline.

## Our mixed recordings

271 recordings, 21.6 minutes, **two speakers** reading the same 136 phrases. Command: `.venv/bin/python -m speech.compare_records`

| Setup | Words wrong (p01 / p02) | Wrong by sound | Russian words written correctly | Got stuck repeating | Speed |
|---|---|---|---|---|---|
| Whisper turbo, `ro` | 90.9% / 79.7% | 40.0% | 0.6% | 6 | 0.142 |
| Whisper turbo, `ro` + word hint | 81.8% / 75.7% | 29.8% | 54.7% | 5 | 0.151 |
| Whisper turbo, `ru` | 80.7% / 80.6% | 33.5% | 75.5% | 1 | 0.153 |
| FraPiz, `ro` | 45.2% / 42.8% | 15.8% | 0.0% | 0 | 0.138 |
| FraPiz, `ro` + word hint | 72.4% / 76.1% | 36.8% | 23.7% | 11 | 0.138 |
| Parakeet v3 | 60.7% / 66.5% | 20.2% | 65.3% | 0 | 0.012 |

- "By sound" turns both sides into plain Latin letters first, so `карточка` and `cartocica` count as close.
- The word hint contains some words that also appear in the phrases.
- The text is what the speaker was asked to read. Small changes they made while speaking count as errors.

### Right department from the transcript

229 bank recordings. Command: `.venv/bin/python -m speech.route_transcripts`

| Setup | Router trained on clean text | + transcripts with mistakes, from the **other** voice | Fraud caught | False fraud alarms |
|---|---|---|---|---|
| Whisper turbo, `ru` | 59.4% | 63.2% | 23/32 | 32/197 |
| FraPiz | 61.3% | 65.6% | 31/32 | 20/197 |
| Parakeet | 63.5% | 64.6% | 22/32 | 22/197 |
| FraPiz + Whisper `ru` | 68.1% | 73.4% | 30/32 | 19/197 |
| **Parakeet + FraPiz** | 67.5% | **73.9%** | **31/32** | **16/197** |
| Exact text (upper limit) | 83% | | 32/32 | |

- Averages over 3 random splits. The fraud columns belong to the second setup.
- No phrase is scored by a router that trained on it, on a near copy, or on that person's voice.
- The two combinations were chosen after seeing the single results, and only two voices were tested. Confirm on the final Test set.

### Merging the two transcripts into one readable text

`speech/polish.py` takes the FraPiz text and replaces a word only if Parakeet wrote a known, similar-sounding Russian word at the same moment.

| | FraPiz | Merged |
|---|---|---|
| Words wrong, both voices | 44.0% | **34.6%** |
| Same, word list without near copies of the phrases | 44.0% | 35.9% |
| Characters wrong | 37.7% | 26.2% |
| Russian words written correctly | 0% | 31% |
| Recordings better / worse / same | | 138 / 1 / 132 |
| Words wrong on pure Romanian (ROMPAR) | 24.55% | 24.62% |

- Use 35.9% as the fair number. The rule was chosen on these recordings, so expect a little less on new speech.
- Routing stays the same within the noise: 74% right, 30 of 32 fraud caught, 15 false alarms in 197, 49% automatic with 5 mistakes in 112.
- Also tried: repairing words from their sound alone. It damaged pure Romanian speech (26.8% wrong), so it was dropped.

## Moldovan accent without mixing

643 clips of Moldovan Parliament speech (ROMPAR test set), 49.3 minutes. Command: `.venv/bin/python -m speech.compare_rompar`

| Model | Words wrong | 95% range | Clips without digits | Speed |
|---|---|---|---|---|
| Whisper turbo, `ro` | **18.1%** | 15.4-21.2% | 19.0% | 0.142 |
| FraPiz, `ro` | 24.6% | 21.2-27.9% | 21.2% | 0.137 |
| Parakeet v3 | 26.9% | 24.4-29.5% | 28.2% | 0.010 |

- Speed is processing time divided by audio length. Lower is faster.
- For cut-off words such as `servi[ciului]`, both the short and the full form are accepted.
- FraPiz writes numbers as words, which costs it points on the 68 clips with digits.

## Conclusion

- Single models mostly write a whole sentence in one language. Combining one that hears Romanian well (FraPiz) with one that writes Russian correctly (Parakeet) makes up for part of this.
- **Working setup for the demo: Parakeet + FraPiz**, with the router also trained on imperfect transcripts. About 74% against 83% from exact text, without training any speech model.
- Training a speech model can still close part of the remaining gap of about 9 points. Suggested model: original Whisper turbo, the most accurate on the Moldovan accent, with Bayesian LoRA. Backup: Parakeet.
- FraPiz was trained on non-commercial recordings: fine for the demo, not for a bank product.
