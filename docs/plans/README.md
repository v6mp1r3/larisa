# Shared rules for the three plans

> **Status (20 December 2026):** all three parts are built and connected. Each plan starts with what really happened. Current numbers: [docs/results.md](../results.md).

Read this first. Each technique has its own plan, at most 10 hours:

1. [Decision model](1-decision-model.md)
2. [Speech-to-text](2-speech-to-text.md)
3. [Tokenizer and text cleanup](3-tokenizer.md)

Background and sources: [research file](../research/moldovan-speech-decision-tokenizer.md).

## How the parts connect

```
audio -> transcribe() -> text -> normalize() -> route() -> department, or a human
         plan 2                  plan 3         plan 1
```

Agree on these in the first 15 minutes, so nobody waits for anyone:

| Function | Input | Output |
|---|---|---|
| `transcribe(wav_path)` | 16 kHz mono WAV | `{"text": str, "also": str, "seconds": float}` |
| `normalize(text)` | any text | cleaned text |
| `route(text)` | cleaned text | `{"department": str, "probability": float, "all": {label: float}, "action": "auto" or "human"}` |

On day one each function can be a stub: `normalize` returns its input, `route` returns `HUMAN`.

## Departments

The codes match the recording file.

| Code | Meaning | Unclear case |
|---|---|---|
| CARD | Lost, blocked, swallowed or new card | Blocked card = CARD |
| CREDIT | Loans, instalments, mortgage | Certificate about a loan = CREDIT |
| TRANSFER | Payments and transfers the customer **did** make | Late salary = TRANSFER |
| APP | Login, password, app errors | Blocked app login = APP |
| FRAUD | Payments the customer **did not** make, scam calls, shared codes | **Always wins** over any other label |
| ACCOUNT | Accounts, statements, personal data, deposits | Statement for an embassy = ACCOUNT |
| HUMAN | Asks for a person, complaint | |
| NONE | Nothing to do with the bank | |

## Spelling

- Russian word: Cyrillic (`карточка`).
- Russian word with a Romanian ending: Latin (`pogasesc`).
- Unclear word: Latin, from the shared list (`magaz`).
- Romanian: `ș ț` with a comma, never `ş ţ`. Numbers as words.

## Data: who may use what

| Set | Source | Use |
|---|---|---|
| **Train** | The 136 texts being recorded now, plus generated data | Training only |
| **Tune** | 60 messages from new people, in their own words | Choosing models and thresholds |
| **Test** | 200 messages from at least 10 other people, in their own words | **Once, at the end** |

- **Deadlines: Tune ready by hour 3, Test ready by hour 8.** Every checkpoint in the three plans depends on them, so start collecting before hour 0.
- Nobody who recorded training texts may appear in Tune or Test.
- To collect Tune and Test, give people a situation ("your card is blocked, call the bank"), not a sentence.
- Aim for at least 25 fraud messages in Test.
- Store as `audio/p01_CARD-03.wav` plus one `labels.csv`: `file,speaker,set,form,department,text`. `form` is `ro`, `ru` or `mixed`.
- Invented details only. Written consent from every speaker. Do not commit voices to a public repository.

## Order of work

| Hours | Plan 1 | Plan 2 | Plan 3 |
|---|---|---|---|
| 0-1 | Baseline | Set up models | Measurement script |
| 1-3 | Generate data | Measure 3 models | Cleanup function **ready at hour 3** |
| 3-6 | Train | Synthetic speech, train | Optional token experiment |
| 6-8 | Thresholds | Choose the winner **at hour 8** | Assemble the full demo |
| 8-10 | Final test together, then rehearse | | |

**If you are fewer than three people:** do plan 1 fully, plan 2 up to its hour-3 checkpoint, and only the cleanup part of plan 3. That is already a working demo.

## Final table for the jury

**Not the planned final test.** The 200 messages from 10 new people were never collected. These are our best honest numbers as of 20 December 2026: the same 115 bank phrases, always with a new phrase and, for speech, a new voice.

| Setup | Routing accuracy | Fraud caught | Sure enough to act alone | Errors among those |
|---|---|---|---|---|
| First demo: two merged speech models -> first router (before) | 74.6% | 15 of 16 | 52 of 115 | 2 |
| Our speech-to-text -> first router | 80.5% | 15 of 16 | 62 of 115 | 3 |
| **Our speech-to-text -> our decision model (after)** | **93.0%** | 15 of 16 | 93 of 115 | 2 |
| Human transcript -> our decision model (upper limit) | 93.9% | 15 of 16 | 95 of 115 | 1 |
| Qwen3.6-27B, offline, on our speech-to-text (its teacher) | 95.7% | 16 of 16 | 99 of 115 | 0 |
| Closed model on the human transcripts (Claude Haiku, Sonnet, Opus 5.5) | 99-100% | 16 of 16 | | |

On 40 real typed messages: ours 31 right, the first router 29, Qwen3.6-27B 37, Claude 37-40. Claude helped to write our phrases and the answer key, which favours it. See the [benchmark](../../benchmark/README.md).

Differences under about 5 points are not proof.
