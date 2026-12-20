# Speech results

**Current result (20 December 2026):** our two trained models writing together get **14.8%** of words wrong on mixed speech,
with a new voice and new phrases. The best open model we started from gets 42.8%. Sections below are in the order the work was done.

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

## Training Whisper on mixed speech

`speech/train_whisper.py`, free Colab T4. Only the decoder is trained (LoRA, 2.1 of 811 million numbers, an 8.5 MB file). Training data: voices p01 and p03, 1,022 synthetic clips (Supertonic 3), 347 plain Romanian clips.

Fair test: voice p02, never trained on, in 4 rounds. In each round the scored phrases (and near copies) were left out of training.

| Setup | Words wrong, mixed | Characters wrong | Russian words right | Words wrong, plain Romanian (150 clips) |
|---|---|---|---|---|
| Original Whisper | 74.0% | 50.2% | 1% | 21.5% |
| Trained on real recordings only | 37.2% | 19.4% | 74% | 17.4% |
| Trained, with synthetic speech | 36.2% | 18.4% | 76% | 21.2% (final model: 17.7%) |
| Previous demo: FraPiz + Parakeet | 31.3% | 24.1% | 35% | 30.0% |
| **New demo: all three combined** | **25.4%** | **18.2%** | 55% | **17.9%** |

Right department on p02: 76.5% before, 79.1% now (88 and 91 of 115, too close to call a proven gain). Automatic: 57% with 5 mistakes in 65.

- Synthetic speech helped only a little.
- The combination rule was chosen on p02, so expect a somewhat worse result on new voices.
- The final model in the demo also trained on p02. **Our three voices can no longer be used to test it.** Only new people can.

## Deeper training and joint writing

`speech/train_more.py`, free Colab T4, night of 19-20 December 2026. Two models trained the same way: **A** from the original Whisper, **B** from FraPiz. New compared with the first training: the top 8 of 32 encoder layers also learn, and our recordings are added in slower and faster versions.

Fair test: three rounds. In each, one of the three voices and a third of the phrases (with near copies) were left out of training. 136 recordings, each phrase once.

| Setup | Words wrong, mixed | Characters wrong | Russian words right | p01 / p02 / p03 | Words wrong, plain Romanian (150 clips) |
|---|---|---|---|---|---|
| Original FraPiz | 42.8% | 37.4% | 0% | 44 / 40 / 45 | 24.8% |
| Earlier demo: FraPiz + Parakeet merged | 33.1% | 26.2% | 31% | 34 / 30 / 36 | |
| A alone | 19.9% | 11.4% | 80% | 19 / 19 / 22 | 18.5% |
| A, searching 4 versions | 17.6% | 9.4% | 85% | 17 / 17 / 20 | 18.7% |
| B alone | 17.5% | 10.8% | 71% | 18 / 16 / 19 | 17.3% |
| A and B averaged into one model | 16.9% | 12.1% | 71% | 17 / 15 / 19 | 15.1% |
| **A and B writing together** | **14.8%** | **9.1%** | **81%** | 15 / 13 / 16 | **14.7%** |
| Vote between five versions | 14.1% | 9.0% | 80% | 15 / 14 / 14 | |

"Writing together": at every word piece, the opinions of both models are averaged and the best piece is written. The vote is slightly better, but needs more models for a difference that could be chance.

Right department, 115 bank recordings, phrase and voice unseen by the router too. These are scores of the **first router**; with our newer decision model the same transcripts get 107 of 115 (93%), see [docs/results.md](../docs/results.md):

| Text from | Right department | Fraud caught | Automatic |
|---|---|---|---|
| Earlier demo | 74.6% | 15/16 | 45%, 2 mistakes in 52 |
| **A and B writing together** | **80.5%** | 15/16 | 54%, 3 mistakes in 62 |
| Exact text (upper limit) | 83.0% | 16/16 | 53%, 3 mistakes in 61 |

- The final models, trained on all voices, get 14.0% on the same plain Romanian clips on the M1 Pro.
- All phrases are read aloud from a list. Free speech is still untested.
- Several setups were compared on the same 136 recordings, so the winner's number is slightly flattering.
- The final models in the demo were trained on all three voices. Only new people can test them now.

## Conclusion

- **Setup in the demo: A and B writing together** (`speech/joint.py`). On a MacBook Air (M1, 8 GB) with the whole server loaded, 14 to 20 seconds for a short message. The older three-model setup remains as a fallback.
- About 1 word in 7 is wrong on read mixed speech from a new voice.
- B starts from FraPiz, which was trained on non-commercial recordings: fine for the demo, not for a bank product. A alone, searching four versions, gets 17.6% without FraPiz. But both models also trained on 347 ROMPAR clips, and ROMPAR states no licence. A product needs our own recordings.

## Uncertainty

95% ranges from resampling the 136 recordings:

| Setup | Words wrong | 95% range | Recordings without a mistake |
|---|---|---|---|
| Original Whisper, `ro` | 69.9% | 59-83% | 0 of 136 |
| Original FraPiz | 42.8% | 40-46% | 0 |
| First demo: FraPiz + Parakeet merged | 33.1% | 31-36% | 7 |
| A alone | 19.9% | 17-23% | 21 |
| B alone | 17.5% | 15-20% | 31 |
| A and B averaged into one model | 16.9% | 15-19% | 29 |
| **A and B writing together** | **14.8%** | 13-17% | **39** |

Writing together beats B alone by 2.8 points (range 1.2 to 4.3) and the averaged model by 2.1 (0.3 to 3.9).

## Speed and memory

MacBook Air (M1, 8 GB), network access blocked for the app, synthetic voice, one recording at a time, two runs each.
Speech to text, both models together: 14 to 16 s for 3.5 s of speech, 18 to 20 s for 6 s, 19 to 27 s for 21 s, 26 to 27 s for 27 s.
The whole server (both speech models, the decision model and the website) used up to 7.9 GB of memory, including compressed and swapped memory.

## Comparison with other models on 20 new sentences

20 sentences written on 20 December, in no training set, spoken by a **synthetic voice**. 203 words.

| Model | Words wrong |
|---|---|
| Whisper large-v3-turbo, original | 85.2% |
| Nemotron 3 Nano Omni 30B (NVIDIA-hosted, accepts audio) | 81.8% |
| Parakeet v3 | 63.1% |
| FraPiz, original | 59.6% |
| First demo: FraPiz + Parakeet merged | 42.9% |
| A alone / B alone | 10.8% / 10.3% |
| **A and B writing together** | **7.4%** |

- **This flatters our models:** they trained on the same family of synthetic voices. Use 14.8% as our real number.
- Nemotron Omni ran with its "thinking" switched off, because with it on it gave no transcript. It is a general model, not a speech recogniser.
- No real recordings were sent to any online service, so there is no comparison with a commercial speech service.
