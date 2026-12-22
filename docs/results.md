# Results

Updated 20 December 2026. Everything here was measured by us. The 115 written phrases were measured on a MacBook Air (M1, 8 GB) and, with the impact test in section 4, on a Mac with Apple M5 (24 GB). The speech, real-message and comparison results were measured offline on a MacBook with M1 Pro (32 GB). Training ran on a free Colab GPU.

**Not final:** the planned test with 200 messages from new people has not been done. Do not call any number below "the final accuracy".

## In short

| Question | Answer |
|---|---|
| How many words are wrong in mixed speech? | **14.8%**, from 42.8% with the best open model we started from |
| Does a spoken message reach the right department? | **107 of 115 (93%)**, for a voice and phrases never heard before. It was 80.5% with our first router |
| And real messages that people typed? | **31 of 40**, from 29. Too few to prove a gain |
| Are our models better than large ones? | **Speech: yes**, in a small test with a synthetic voice. **Choosing the department:** close on our phrases (94%, the best 97 to 100%), clearly behind on real messages |
| What is our advantage then? | Weights we trained ourselves, offline on one laptop, about 40 ms per decision on text, and no message leaves the bank |

## 1. Transcript: how many words are wrong?

| Setup | Mixed speech | Plain Moldovan Romanian |
|---|---|---|
| Original Whisper | 70% | 22% |
| FraPiz (Whisper tuned on Moldovan lessons) | 43% | 25% |
| Our first demo: two existing models merged | 33% | |
| Model A alone (trained, from Whisper) | 20% | 19% |
| Model B alone (trained, from FraPiz) | 18% | 17% |
| **A and B writing together** | **15%** | **15%** |

Mixed speech: 136 recordings. In each of three rounds, one of three voices and a third of the phrases were kept out of training. Plain Romanian: 150 clips from the Moldovan Parliament. The 95% range for the last row is 13 to 17%. Details: [speech/results.md](../speech/results.md).

## 2. Routing: does the message reach the right department?

**The decision model changed on 20 December 2026.** Before, only the last layer was ours, on top of the frozen open model BGE-M3. Now half of the model is trained by us (151 million numbers). It learned from a larger open model, Qwen3.6-27B, which ran offline on our Mac and is not needed any more. How: [router/teach/](../router/teach/README.md).

| Setup | Right department | Fraud caught | False alarms | Tested on |
|---|---|---|---|---|
| Exact text, no training | 59% | | | 115 written phrases |
| Exact text, first router | 83% | 16 of 16 | 7 | same |
| Exact text, **our decision model** | **94% (108)** | 15 of 16 | 4 | same |
| Speech, first router | 80.5% | 15 of 16 | 7 | 115 recordings, new voice and phrases |
| Speech, **our decision model** | **93% (107)** | 15 of 16 | 3 | same |

- **The gain is far larger than chance:** compared with the first router, two runs averaged fix 13 phrases and break none; on speech they fix 14 and break 1.
- **It can do more alone:** it is sure about 93 of 115 spoken messages, with 2 mistakes. The first router was sure about 62, with 3.
- **The one scam it does not recognise goes to a person,** because the model is unsure about it (45%). The same happens on exact text.
- **The test phrases are tidy, like the training messages.** That helps the new model.

**Spelling cleanup** still helps: with Russian words typed in Latin letters it raises the right department from 85% to 91%. On the real messages it changes nothing. Details: [cleanup/results.md](../cleanup/results.md).

### 40 real Moldovan messages

People read our [situation cards](recording/situation-cards.md) and typed an answer in their own words. They are full of slang, swearing and Russian words in Latin letters, without diacritics: *"neam facut o cartocica novia"*, *"am platit arenda prin banca vostra, da hozeainul zase ca n-a prinit nica"*.

| | First router | Our decision model |
|---|---|---|
| Right department | 29 of 40 | **31 of 40** |
| Fraud caught | 8 of 8 | 8 of 8 |
| False fraud alarms | 3 | 5 |
| Sure, and right | 17 | 18 |
| Sure, but wrong | 0 | 1 (a card message taken for fraud, so a person gets it anyway) |

- 31 against 29 is **not** a proven gain, and with 40 messages the true accuracy could be about 13 points higher or lower.
- The first router saw them once, unchanged. Since then we have looked at these 40 several times while comparing ideas, although the winner was not chosen with them. **A clean test needs new people.**
- These are written messages, so they test routing, not speech.

**Reviews, also not written by AI:** on 58 random critical reviews of Moldovan bank apps (App Store, public), the first router was right on 50. Almost all reviews are about apps, so always answering "app" would score 51. Only about 12 of 468 Romanian reviews contain a Russian-origin word, so this says nothing about mixed speech. Labels: one person's judgement (Claude), set before seeing the answers.

## 3. Compared with large models

Full tables, questions and code: [benchmark/](../benchmark/README.md). All models got the same written instructions. Ours was trained for the task; the others were not.

| Model | Our 115 phrases | 40 real messages |
|---|---|---|
| **Ours, the new decision model** | 94% (108/115) | 75% (30/40) |
| Qwen3.6-27B, offline on our Mac (its teacher) | 97% (112/115) | 92% (37/40) |
| Ours, the first router | 83% (96/115) | 70% (28/40) |
| Claude Opus 5.5 | 99% (114/115) | 100% (40/40) |
| Claude Sonnet 5.5 | 100% (115/115) | 98% (39/40) |
| Claude Haiku 5.5 | 99% (114/115) | 92% (37/40) |
| Nemotron 3.5 Super 120B | 98% (113/115) | 95% (38/40) |
| Nemotron 3.5 Lightning 30B | 92% (106/115) | 82% (33/40) |
| Inkling 2 Small | 98% (113/115) | 100% (40/40) |
| Inkling 2 Mini | 93% (107/115) | 72% (29/40) |
| Nemotron 3 Nano Omni 30B | 91% (105/115) | 70% (28/40) |
| Laguna XS 2.1 | 90% (104/115) | 68% (27/40) |

**Compared with "System One" decision models** (like Jev: text and options in, probabilities out, no written answer). Ours works the same way, but only for our 8 departments. [Details](../benchmark/README.md#compared-with-system-one-decision-models)

| Model | Size | Our 115 phrases | 40 real messages |
|---|---|---|---|
| pplx-decider-v1.3, Perplexity | 27 billion | 97% (112/115) | 95% (38/40) |
| **Ours** | 0.57 billion | 94% (108/115) | 75% (30/40) |
| d1-2B, Liquid AI | 1.9 billion | 79% (91/115) | 48% (19/40) |
| GLiNER2.5-multi-Decide, Fastino | 0.29 billion | 62% (71/115) | 50% (20/40) |

**What this means**
- **On our mixed phrases, our small model now beats the four smaller hosted models** and comes close to the largest ones.
- **On real messages the largest models are still clearly better:** 37 to 40 of 40, against 31.
- **Language is not our problem:** 108 mixed, 106 Romanian and 108 Russian of the same 115 phrases.
- **A large model can run on our own laptop too.** Qwen3.6-27B gets 37 of the 40 real messages offline, in about 1 second each, but needs 17 GB of memory. It is our teacher, and a possible fallback.
- **This comparison favours Claude:** it helped to write our phrases and the answer key.

On speech, 20 new sentences with a synthetic voice: ours 7.4% of words wrong, an NVIDIA-hosted model that accepts audio 81.8%, the open models on this Mac 60 to 85%. That flatters us, because we trained on the same family of voices.

## 4. Speed, capacity and what Larisa does alone

Measured on 20 December 2026 with [benchmark/impact_test.py](../benchmark/impact_test.py), against the whole running server (router, speech, cleanup, database), offline, with no model server in between. **This run used a Mac that reports Apple M5 with 24 GB, not the M1 Pro in the line at the top.** The M1 Pro and the 8 GB MacBook Air were measured separately, below. Raw numbers: [benchmark/results/impact.json](../benchmark/results/impact.json).

| | |
|---|---|
| Training | Free Colab GPU |
| Running | One laptop, no fee per message |

**Mac with Apple M5, 24 GB** (impact test):

|  |  |
|---|---|
| Written message, answer back | **24 ms** middle, 30 ms for 95 of 100 (345 messages) |
| Spoken message, answer back | 633 ms middle for 4 s of audio, 1.5 s for 22 s of audio |
| Speech to text alone | 593 ms middle (4 s clips) |
| Choosing the department | 16 ms middle |
| Work per second of audio | 0.17 s for 4 s clips, 0.07 s for a 22 s message |
| Server memory | 1.5 GB resident (`ps`, the server process alone). Not comparable with the 7.6 GB measured earlier on the M1 Pro: a different Mac, and `ps` may not count all memory used by the graphics chip |
| Connections to other computers | **0**, checked with `lsof` after the whole run |

**MacBook Air M1, 8 GB** (the target hardware, network blocked for the app, synthetic voice, one message at a time):

|  |  |
|---|---|
| Voice message, 3 to 6 s of speech, on an 8 GB Mac | 25 to 31 s |
| Voice message, 27 s of speech | 41 to 43 s |
| Writing down the speech alone | 14 to 20 s for 3 to 6 s, about 27 s for 27 s |
| Choosing the department, typed text | about 40 ms (11 to 13 s right after a voice message, when memory is swapped) |
| Memory, whole server | up to 7.9 GB, 7.0 GB after the test |

**How much Larisa does alone.** Each phrase in its own new chat. "Alone" means she answered without a person and without a question.

| 115 phrases | Mixed | Romanian | Russian |
|---|---|---|---|
| Answered alone | 54 | 57 | 51 |
| of which wrong department | 0 | 0 | 1 |
| Asked one question first | 33 | 30 | 36 |
| Sent to a person | 28 | 28 | 28 |
| Right department in the end | 108 | 106 | 108 |
| Scams sent to a person at once | 15 of 16 | 16 of 16 | 16 of 16 |
| False fraud alarms | 4 | 3 | 3 |

- The scam that was not sent at once: *"Am plătit за телефон pe internet și продавец a dispărut"*. Larisa was only 46% sure and asked one question. A second unclear answer would send it to a person. This was not tested.
- The one wrong answer: *"Мне пишет ошибку, когда я хочу оплатить счёт за услуги"* went to TRANSFER (87% sure) instead of APP.
- About **47% answered alone** (162 of 345), and 1 wrong in those 162. These are tidy phrases, so real messages will do worse: on the 40 real messages the new decision model is right on 31.

**Spoken messages.** 40 Romanian phrases, spoken by a synthetic voice (Piper, Raluca) and sent as audio. Words wrong: **6.4%**. Right department: 39 of 40. Answered alone: 19, sent to a person: 7, one question first: 14. The voice is clean and Romanian only, so this is better than real mixed speech (15%, section 1).

**Several customers at once.** The server does one speech job at a time, so customers wait in line:

| Customers at once | Written: middle wait | Written: messages a minute | Spoken (4 s): middle wait | Audio handled per second |
|---|---|---|---|---|
| 1 | 22 ms | 2,400 | 634 ms | 6.1 s |
| 2 | 29 ms | 3,600 | 1.2 s | 5.7 s |
| 4 | 60 ms | 3,700 | 2.4 s | 5.3 s |
| 8 | 124 ms | 3,700 | | |
| 16 | 253 ms | 3,700 | | |

Written messages top out near 3,700 a minute, and the wait grows in a straight line with the number of customers. Speech tops out near 5 to 6 seconds of audio per second, and a second customer doubles the wait. At that rate, 30-second messages would take about 5 s each in the worst case, so one computer handles about 700 an hour at full load.

**Not measured:** speed on a Mac mini M4; the impact test (several customers at once, how much runs alone) on the 8 GB Air or the M1 Pro; more than 16 written or 4 spoken customers at once; replies written from documents (not built); a real queue across several computers (not built); free speech and real voices.

## What we must say openly

- Every phrase was **read aloud** from a list. Free speech will be harder.
- Three voices are few.
- Several setups were compared on the same recordings, so the winner is slightly flattered.
- The phrases and the situations behind the training messages were written with AI. 294 of the 480 situations were worded by a closed model (Claude Haiku), and 16 were corrected by Claude Sonnet. The organisers allowed this. The decision model also learned from 1,417 messages written by Qwen and 847 public ones, and all its training answers come from Qwen, an open model. A version without any Claude text gets 105 of 115 phrases and 103 of 115 spoken messages, but misses more fraud.
- FraPiz was trained on non-commercial recordings, and ROMPAR, which we also trained on, states no licence. The current speech models are for a demo, not for a commercial bank product.
- On real messages, the largest models choose the department better than ours.
- Our decision model starts from BGE-M3, an open model (MIT licence). We trained its upper half.
- Differences of a few points between setups are not proof.

## Still to do

- [ ] 200 messages from at least 10 new people, **spoken freely**, for the one final test
- [ ] Real messages from other people, to teach the decision model slang and grow the word list
- [x] Closed and open large models on the same messages, for comparison
