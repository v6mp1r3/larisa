# Benchmark: our decision model against large models

Run on 20 December 2026. Question: how good is our small, offline decision model compared with large models hosted by NVIDIA, with Claude and with Qwen3.6-27B on our own Mac, on bank messages in mixed Moldovan, in Romanian and Russian, and on other tasks?

**Short answer:** on our mixed phrases our new model beats the smaller hosted models and comes close to the largest ones. On 40 real messages the largest models are still clearly better.

**Two versions of ours.** The *first router* was a frozen open text model with a small classifier on top. After it lost this benchmark, we trained half of the model ourselves, with Qwen3.6-27B as the teacher: the *new decision model*, see [router/teach/](../router/teach/README.md). The new one is made for the bank only. The first recipe was also retrained for the other tasks.

## Right category

| Model | Bank, mixed | Bank, Romanian | Bank, Russian | Bank, 40 real | Town hall, mixed | Voice commands, Romanian | BANKING77, English |
|---|---|---|---|---|---|---|---|
| **Ours, the new decision model** | 94% (108/115) | 92% (106/115) | 94% (108/115) | 75% (30/40) | – | – | – |
| Qwen3.6-27B, offline on our Mac (its teacher) | 97% (112/115) | 97% (112/115) | 98% (113/115) | 92% (37/40) | – | – | – |
| Ours, the first router | 83% (96/115) | 82% (94/115) | 83% (95/115) | 70% (28/40) | 86% (55/64) | 87% (131/150) | 94% (144/154) |
| First router, 10 examples per category | – | – | – | – | – | 75% (113/150) | 90% (138/154) |
| Claude Opus 5.5 | 99% (114/115) | 99% (114/115) | 99% (114/115) | 100% (40/40) | 100% (64/64) | 91% (137/150) | 91% (140/154) |
| Claude Sonnet 5.5 | 100% (115/115) | 100% (115/115) | 100% (115/115) | 98% (39/40) | 100% (64/64) | 89% (134/150) | 84% (129/154) |
| Claude Haiku 5.5 | 99% (114/115) | 99% (114/115) | 98% (113/115) | 92% (37/40) | 98% (63/64) | 85% (128/150) | 84% (130/154) |
| Nemotron 3.5 Super 120B | 98% (113/115) | 97% (112/115) | 97% (112/115) | 95% (38/40) | 98% (63/64) | 81% (121/150) | 85% (131/154) |
| Nemotron 3.5 Lightning 30B | 92% (106/115) | 90% (104/115) | 94% (108/115) | 82% (33/40) | 94% (60/64) | – | – |
| Inkling 2 Small | 98% (113/115) | – | – | 100% (40/40) | – | – | – |
| Inkling 2 Mini | 93% (107/115) | 95% (109/115) | 96% (110/115) | 72% (29/40) | 100% (64/64) | – | – |
| Nemotron 3 Nano Omni 30B | 91% (105/115) | 93% (107/115) | 93% (107/115) | 70% (28/40) | 95% (61/64) | 77% (115/150) | 77% (118/154) |
| Laguna XS 2.1 | 90% (104/115) | 90% (104/115) | 90% (103/115) | 68% (27/40) | 92% (59/64) | – | – |

## Bank messages: fraud and automatic decisions

| Model | Fraud caught, mixed | False alarms | Automatic with at most 5% mistakes | Fraud caught, 40 real | False alarms | Automatic with at most 5% mistakes |
|---|---|---|---|---|---|---|
| **Ours, the new decision model** | 15 of 16 | 4 | 113 of 115 | 8 of 8 | 6 | 21 of 40 |
| Qwen3.6-27B, offline on our Mac (its teacher) | 16 of 16 | 1 | 115 of 115 | 7 of 8 | 1 | 35 of 40 |
| Ours, the first router | 16 of 16 | 7 | 52 of 115 | 8 of 8 | 4 | 23 of 40 |
| Claude Opus 5.5 | 16 of 16 | 0 | 115 of 115 | 8 of 8 | 0 | 40 of 40 |
| Claude Sonnet 5.5 | 16 of 16 | 0 | 115 of 115 | 8 of 8 | 1 | 40 of 40 |
| Claude Haiku 5.5 | 16 of 16 | 0 | 115 of 115 | 8 of 8 | 1 | 38 of 40 |
| Nemotron 3.5 Super 120B | 16 of 16 | 0 | 115 of 115 | 8 of 8 | 1 | 40 of 40 |
| Nemotron 3.5 Lightning 30B | 16 of 16 | 1 | 101 of 115 | 8 of 8 | 0 | 7 of 40 |
| Inkling 2 Small | 16 of 16 | 0 | 115 of 115 | 8 of 8 | 0 | 40 of 40 |
| Inkling 2 Mini | 15 of 16 | 0 | 112 of 115 | 7 of 8 | 0 | 29 of 40 |
| Nemotron 3 Nano Omni 30B | 14 of 16 | 0 | 95 of 115 | 6 of 8 | 2 | 0 of 40 |
| Laguna XS 2.1 | 16 of 16 | 2 | 41 of 115 | 7 of 8 | 7 | 1 of 40 |

"Automatic with at most 5% mistakes": how many messages could go out without a person if each model acted only above its own best confidence limit. That limit is chosen on the same messages, for every model, so all of these numbers are flattering. In the demo our model uses a fixed limit of 85%, chosen without these tests: on the phrases it is sure about 95, with 1 mistake, and on the 40 real messages in their original form about 19, with 1 mistake.

## What we learn

1. **Training our own weights worked on our phrases.** 108 of 115 instead of 96 in mixed Moldovan, 106 instead of 94 in Romanian, 108 instead of 95 in Russian. On mixed Moldovan that is more than the four smaller hosted models (104 to 107). In pure Romanian and Russian it is about level with them.
2. **Real messages are still hard.** Ours gets 30 of 40 here, the first router 28. Inkling 2 Small gets 40, Claude 37 to 40, Nemotron 3.5 Super 120B 38, and Qwen3.6-27B on our own Mac 37.
3. **Most smaller hosted models are no better on real messages:** three of them get 27 to 29, Nemotron Lightning 30B gets 33.
4. **Our first recipe works when it has real examples.** Retrained on public training data, it beats the Nemotron models on voice commands and every model on BANKING77. With only 10 examples per category it still gets 90% on BANKING77.
5. **Fraud:** the new model misses one of 16 scams in the phrases, and is unsure about it, so a person gets it. It raises fewer false alarms than the first router on the phrases (4 instead of 7), but more on the real messages (6 instead of 4).
6. **What ours offers:** weights we trained ourselves, offline, on a laptop, about 40 ms per message, and no message leaves the bank.

## Compared with "System One" decision models

A System One model reads a text and a list of options, and gives a probability for every option in one step, without writing an answer. [Jev](https://docs.typesafe.ai/api/system-one) started this type of model in September 2026.

**Is ours one? In how it works, yes. In what it can do, only partly.**

| | Jev and similar models | Ours |
|---|---|---|
| One step, no written text | yes | yes |
| A probability for every option | yes | yes |
| Same answer when asked again | the open ones yes, Jev not always (1% changed, [reported](https://arxiv.org/abs/2612.22646)) | yes: 385 messages asked twice, 0 answers changed |
| New question or new options at any time | **yes** | **no**: always the same 8 bank departments, a change means training again |
| Several questions, yes/no, scores, pictures | most of them | no |

So ours is a System One model made for a single task.

| Model | Size | Bank, mixed | Bank, Romanian | Bank, Russian | Bank, 40 real | Town hall, mixed | Voice commands, Romanian | BANKING77, English | Time per bank message |
|---|---|---|---|---|---|---|---|---|---|
| pplx-decider-v1.3, Perplexity, hosted by NVIDIA | 27 billion | 97% (112/115) | 98% (113/115) | 98% (113/115) | 95% (38/40) | 98% (63/64) | 90% (135/150) | 94% (144/154) | 533 ms, over the internet |
| **Ours** | 0.57 billion, 0.15 trained by us | 94% (108/115) | 92% (106/115) | 94% (108/115) | 75% (30/40) | cannot | cannot | cannot | **16 ms** |
| **Qwen3.6-27B read in one step**, offline on our Mac | 27 billion | 97% (112/115) | running | running | 92% (37/40) | 98% (63/64) | running | running | 4,400 ms |
| Our Jev-style model (`router/system_one.py`) | 0.57 billion | 90% (104/115) | 89% (102/115) | 90% (104/115) | 60% (24/40) | 75% (48/64) | 65% (97/150) | 78% (120/154) | 65 ms |
| The same, 18 minutes of training earlier | 0.57 billion | 90% (104/115) | 89% (102/115) | 92% (106/115) | 60% (24/40) | 73% (47/64) | 59% (88/150) | 75% (116/154) | 67 ms |
| d1-2B, Liquid AI, on our Mac | 1.9 billion | 79% (91/115) | 75% (86/115) | 80% (92/115) | 48% (19/40) | 86% (55/64) | 66% (99/150) | 90% (139/154) | 278 ms |
| GLiNER2.5-multi-Decide, Fastino, on our Mac | 0.29 billion | 62% (71/115) | 60% (69/115) | 59% (68/115) | 50% (20/40) | 50% (32/64) | 54% (81/150) | 60% (92/154) | 54 ms |

| Model | Fraud caught, mixed | False alarms | Fraud caught, 40 real | False alarms | Sure (85% or more), mixed | of these wrong | Brier score, mixed / real |
|---|---|---|---|---|---|---|---|
| pplx-decider-v1.3 | 16 of 16 | 1 | 8 of 8 | 0 | 98 of 115 | 0 | 0.04 / 0.14 |
| **Ours** | 15 of 16 | 4 | 8 of 8 | 6 | 95 of 115 | 1 | 0.09 / 0.27 |
| Qwen3.6-27B read in one step | 16 of 16 | 2 | 7 of 8 | 1 | 107 of 115 | 1 | 0.04 / 0.11 |
| Our Jev-style model | 14 of 16 | 3 | 7 of 8 | 8 | 88 of 115 | 3 | 0.16 / 0.51 |
| d1-2B | 6 of 16 | 1 | 1 of 8 | 0 | 43 of 115 | 0 | 0.32 / 0.66 |
| GLiNER2.5-multi-Decide | 1 of 16 | 2 | 0 of 8 | 1 | 11 of 115 | 1 | 0.57 / 0.69 |

The Brier score says how good the probabilities are: 0 is perfect, lower is better.

- **Qwen3.6-27B can be used like Jev without any training:** we read only the probability of each option letter ([teacher.py](../router/decider4b/teacher.py)). It is level with Perplexity's model on our bank messages and town-hall requests, and runs offline, but needs 17 GB and 3 to 4.5 seconds per message.
- **Our Jev-style model is weaker than the current one on every bank test,** but it takes any question. On the branch `jev-decider-4b` the website uses both, see below. The next try starts from a stronger model: [handoff](../router/decider4b/HANDOFF.md).
- **Ours beats the two small ones** on bank messages in every language. The chance that this is luck is under 1% on the phrases and about 4% on the 40 real messages.
- **Perplexity's model is better than ours**, clearly on the real messages (38 against 30). On the mixed phrases the difference (112 against 108) can be luck. It is about 50 times larger and its full version needs about 49 GB of memory, more than our Mac has. Smaller compressed versions exist, we did not test them.
- **For a fixed task, training beats size.** Our first recipe, trained on the BANKING77 examples, gets the same 144 of 154 as Perplexity's model, and 131 against 135 of 150 on voice commands.
- **This comparison helps us:** ours was trained for these 8 departments. The others saw them for the first time, with only a description. That is also their strength: they work on a new task without training.
- GLiNER was asked in two ways. The table shows the way that was better on the bank messages, with descriptions and without the rules for unclear cases. With the rules it got 49 of 115 on the mixed phrases.
- d1-2B ran in its 8-bit version. Our fraud rule (20% is enough) is used only for ours. With the same rule d1-2B still catches 6 of 16 scams in the mixed phrases.
- **Not tested:** Jev itself (needs an account and sends the messages to its servers), and NVIDIA's Nemotron 3.5 Decision 8B (out of order at NVIDIA on this day).

### Two models together (branch `jev-decider-4b`)

The same fraud rule for all: 20% is enough.

| Who decides | Mixed /115 | Romanian /115 | Russian /115 | Real /40 | Scams found /56 | False alarms /329 |
|---|---|---|---|---|---|---|
| Current model alone (`DECISION_MODEL=own`) | **108** | **106** | **108** | **30** | **55** | **16** |
| Jev-style model alone | 104 | 101 | 105 | 24 | 51 | 22 |
| Alarm if either one sees fraud | 103 | 104 | 104 | 22 | 55 | 28 |
| **Jev chooses, the current model decides fraud** (`DECISION_MODEL=jev`) | 104 | 105 | 104 | 25 | **55** | **16** |

Alone, the Jev-style model missed "someone called from the bank, said my card is damaged and asked for the numbers". With the current model as fraud guard it is as safe, but less sure: 66 of 115 phrases are handled without a question or a person. The pair was chosen with these same tests, so its numbers are slightly flattering.

## The tests

| Test | Messages | Categories | Source |
|---|---|---|---|
| Bank, mixed | 115 | 8 | our phrases from [the recording texts](../docs/recording/moldovan-texts-to-read.md) |
| Bank, Romanian / Russian | 115 each | 8 | the same phrases, translated by Claude ([bank_ro_ru.txt](bank_ro_ru.txt)) |
| Bank, 40 real | 40 | 8 | typed by people from [situation cards](../docs/recording/situation-cards.md). Private, not in this folder |
| Town hall, mixed | 64 | 8 | invented requests, written by Claude ([town_hall.txt](town_hall.txt)) |
| Voice commands, Romanian | 150 | 60 | random part of the test set of [MASSIVE 1.1](https://github.com/alexa/massive), Amazon, CC BY 4.0 |
| BANKING77, English | 154 | 77 | two per category from the test set of [BANKING77](https://github.com/PolyAI-LDN/task-specific-datasets), PolyAI, CC BY 4.0 |

## How it was done

- Questions, order and instructions were fixed before any model was run, and not changed afterwards.
- **Everyone got the same written instructions**, with a description of each category. No examples were given.
- **Ours was trained for each task; the others were not.** Bank: no phrase is scored by a model that trained on it, on its translation or on a near copy. Town hall: learns from 56 messages, scored on the other 8, in turns. Public tests: learns from their own training sets (11,514 and 10,003 examples).
- NVIDIA models got one message at a time, temperature 0. Claude models read each test as a list, in this app, with no access to the answers. We checked which files they opened.
- In the 40 real messages, four first names and places were replaced before sending. That changed one answer of each of our models: 28 instead of 29 for the first router, 30 instead of 31 for the new one. Qwen on our Mac read the original messages, because nothing was sent.

## Impact test: speed, capacity, how much runs alone

`impact_test.py` measures the running server end to end: 345 written phrases (each in a new chat), 40 spoken phrases from a synthetic voice, 1 to 16 customers at once, memory and connections to other computers. Results: [results/impact.json](results/impact.json), summary in [docs/results.md](../docs/results.md), section 4.

```bash
DEMO_STUB_MODE=0 DEMO_DB_PATH=/tmp/impact.db .venv/bin/uvicorn backend.main:app --port 8011   # a separate server and database
.venv/bin/python benchmark/impact_test.py --base http://127.0.0.1:8011 --pid <process id of that server>
```

Use a separate database: the test creates about 1,000 chats. The voice is synthetic and Romanian only, so speech numbers are better than real speech.

## Limits

- **The new model was trained after the first benchmark.** Messages close to the test phrases were left out of its training, but the phrases are tidy, like its training messages.
- **Claude has an advantage:** it helped to write our phrases, the translations, the town-hall requests and the answer keys.
- Claude saw the three language versions of the bank phrases in one session, so those three scores are not independent.
- The public tests are old enough to be in the large models' training data. Claude Opus said it remembered how BANKING77 labels PIN questions.
- 40 real messages are few. 30 of 40 could really be between 60% and 86%, and 38 of 40 between 83% and 99%. We have also used them several times while comparing ideas, although no winner was chosen with them.
- "–" means not run. NVIDIA limits requests per account. Kimi K3.1 Pro, Step 5 and MiniMax M3.1 Flash gave no answer within 280 seconds, Nemotron 3 Ultra 550B and Nemotron 3.5 Decision 8B were out of order, Qwen4 35B refused with "too many requests", and GLM 5.3 Flash needed 98 seconds for one answer.
- Middle time per answer, over the internet and with limits: Laguna 0.6 s, Nano Omni 2.1 s, Super 120B 3.5 s, Inkling 2 Mini 6.2 s, Lightning 30B 8.6 s, Inkling 2 Small 29 s. These say little about the models' real speed.

## Run it again

```bash
.venv/bin/python -m benchmark.build            # questions; see the file for the two downloads
.venv/bin/python -W ignore -m benchmark.run_ours
.venv/bin/python -m benchmark.run_nvidia 4 nvidia/nemotron-3.5-super-vl-120b-a12b
.venv/bin/python -m benchmark.score            # the first two tables
.venv/bin/python -m benchmark.run_system_one nvidia perplexity-ai/pplx-decider-v1.3
.venv/bin/python -m benchmark.run_system_one http://127.0.0.1:8091 d1-2B    # needs llama-server 1.2.0, see below
out/system_one/venv/bin/python -m benchmark.run_gliner                      # needs its own environment, see the file
.venv/bin/python -W ignore -m benchmark.score_system_one --ours             # ours, one message at a time
.venv/bin/python -W ignore -m benchmark.score_system_one                    # the System One tables
```

For d1-2B: `hf download LiquidAI/d1-2B-GGUF d1-2B-Q8_0.gguf --local-dir out/system_one/d1-2B` (1.85 GB), then `llama-server -m out/system_one/d1-2B/d1-2B-Q8_0.gguf -b 8192 -ub 8192 -c 8192 --parallel 1 -ngl 99 --port 8091`.

`results/` holds every answer, except those to the private messages. `run_nvidia` sends the questions online: use only invented or public messages, or messages whose authors agreed.
