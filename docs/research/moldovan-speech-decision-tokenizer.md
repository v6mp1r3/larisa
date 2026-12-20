# Research: decision model, speech-to-text and tokenizer for Moldovan speech

Researched 19 December 2026, **before** anything was built. This is the input for three separate plans, not a plan itself. What we built and measured since then is in [docs/results.md](../results.md).

**Evidence labels**
- **Measured**: I ran it on this Mac.
- **Reported**: the authors' own number. I did not reproduce it.
- **Estimate**: my calculation. The assumption is stated.

## 1. Main conclusions

1. **I found no public dataset of mixed Romanian-Russian speech or text from Moldova.** Making a small one is the team's most valuable contribution, and all three techniques need it.
2. **There is more Moldovan Romanian audio than expected.** WorldSpeech has 1,059.5 hours from the Moldovan Parliament. ROMPAR has human-annotated clips labelled by dialect.
3. **The FraPiz Whisper model is promising but unproven for a bank call.** Its 3.18% word error rate comes from lesson recordings whose speakers and videos were also in training.
4. **Decide first how Russian words are spelled.** Writing them in Cyrillic (`приложение`, not `prilojenie`) cut tokens by 12-16% in my test and kept the meaning closer. It needs no tokenizer training.
5. **Do not start with a new tokenizer.** It is the riskiest of the three, and it barely affects the cost of a short routing decision.
6. **Judge everything by one final number:** how often a spoken message reaches the right department.

### How the parts connect

```
audio -> speech-to-text -> text -> cleanup -> model's own tokenizer -> decision model -> department or human
```

- Speech-to-text outputs **text**, not tokens the next model can use. Each model has its own tokenizer.
- A tokenizer is tied to its model. Replacing it means new embeddings and more training.
- The decision model can be the open-weight model itself. A separate chatbot model is not needed for routing.

## 2. The language

Linguistically and officially this is Romanian, so datasets and models use the code `ro`. "Romanian as spoken in Moldova" is the safer wording for a jury.

| Feature | Example | What it breaks |
|---|---|---|
| Russian word with Romanian grammar | `pogasesc creditu` | Speech-to-text and tokenizer |
| Full switch to Russian | `Pot să închid счёт досрочно?` | Language detection |
| Local pronunciation | `di`, `pi`, `șî`, `o zvonit` | Speech-to-text |
| No diacritics in chat | `vreau sa inchid contul` | Decision model |
| Older spelling | `sînt`, `învăţămînt` with cedilla `ţ` | Speech-to-text scoring, tokenizer |

Academic work confirms frequent switching, including Romanian endings on Russian words ([bilingualism study](https://www.researchgate.net/publication/267852153_Attitudes_toward_bilingualism_a_case_study_of_the_Moldovan-Russian_bilinguals)). A [Moldova State University thesis](https://www.anacec.md/files/Galben-asbtract.pdf) describes a Teams/Slack corpus in Romanian, Russian and English. I found no public release.

### Speech datasets

| Dataset | Contents | Good for | Limits |
|---|---|---|---|
| [WorldSpeech `ro_md`](https://huggingface.co/datasets/disco-eth/WorldSpeech) | 1,059.5 h, 249,943 clips, Moldovan Parliament | Accent, spontaneous speech | CC BY-NC. Transcripts are edited, not word for word. The same session appears in train and test. |
| [ROMPAR](https://huggingface.co/datasets/avramandrei/rompar) | 17.8 h, human-annotated, 46% Moldovan | **Independent test set** (643 Moldovan test clips) | Formal speech. No licence on the card. |
| [FraPiz v1](https://huggingface.co/datasets/FraPiz/moldovan-dialectal-romanian-speech-corpus) / [v2](https://huggingface.co/datasets/FraPiz/moldovan-dialectal-romanian-speech-corpus-v2) | 70.7 h / 111.9 h | Moldovan accent | Scripted lessons and readings. Rights reserved, non-commercial. v1 names the teachers. |
| [MInDS-14 `ru-RU`](https://huggingface.co/datasets/PolyAI/minds14) | 539 spoken **banking** requests, 8 kHz phone audio, 14 intents | Russian banking speech | CC BY 4.0. No Romanian. |
| [Common Voice](https://huggingface.co/datasets/fsicoli/common_voice_22_0) | Romanian and Russian read speech | Mixing the two languages | CC0. Not Moldovan. |

I could not confirm whether WorldSpeech `ro_md` contains Russian speech, because the search service timed out. Check this early: it could hold real switching.

### Text datasets

| Dataset | Use | Licence |
|---|---|---|
| [MASSIVE](https://huggingface.co/datasets/AmazonScience/massive) | Same requests in `ro-RO` and `ru-RU`: good raw material for mixed sentences | CC BY 4.0 |
| [BANKING77](https://huggingface.co/datasets/PolyAI/banking77) | Banking intents in English, to translate and mix | CC BY 4.0 |
| [MOROCO](https://github.com/butnaruandrei/MOROCO) | 33,564 Moldovan and Romanian news texts | Conflicting: the repository says non-commercial |
| `servicii.gov.md` API | Parallel Romanian, Russian and English text | Public site. Reuse terms not checked. |

### Substitutes for the missing mixed data

A second search (Hugging Face, Zenodo, GitHub, arXiv, web) also found no public mixed Romanian-Russian dataset from Moldova.

| Source | Use | Limits |
|---|---|---|
| Wiktionary: [Romanian words borrowed from Russian](https://en.wiktionary.org/wiki/Category:Romanian_terms_borrowed_from_Russian) (679) and [Moldavian regional words](https://en.wiktionary.org/wiki/Category:Moldavian_Romanian) (242) | Word lists for generating sentences | Includes old and standard words; pick the ones people say |
| [KSC2](https://huggingface.co/datasets/issai/Kazakh_Speech_Corpus_2) | About 1,200 h of Kazakh speech, some mixed with Russian | Different main language: an experiment only. The card says MIT; another source says CC BY 4.0. |
| [Moldovan Telegram list](https://github.com/alpinweis/telegram-list-md) | See how people really write | Not a dataset. Check the rules and remove personal data. |
| [ROLINC researchers](https://rolinc.org/past-talks/) | A talk describes Romanian-Russian fieldwork recordings from Moldova and Dobrogea (seen through search only) | No public download found; contact them |

### Existing solutions

- [Kallina](https://kallina.info/en/country/moldova) sells Romanian/Russian voice agents in Moldova and claims to switch mid-call. I found no published accuracy.
- Your difference would be open, local and measured.

## 3. How good is the FraPiz Whisper model?

[Model card](https://huggingface.co/FraPiz/whisper-large-v3-turbo-moldovan-romanian), Apache-2.0, 3.24 GB.

| | Word error rate (reported) |
|---|---|
| Original Whisper large-v3-turbo | 18.85% |
| FraPiz fine-tune | 3.18% |

**Why not to trust 3.18% for your case**
- The card says the test has unseen segments, but **not unseen speakers or videos**.
- The audio is planned lesson speech. The card warns about mixed language, noise and spontaneous speech.
- File-level transcripts were *generated* before segmentation, and errors remain. I saw `corpului celulă` in the first rows. The score may partly reward copying another system's mistakes.
- **I found no sign of mixed speech in its data (measured).** I searched v1 for 13 common Russian loanwords in Latin spelling (such as `karta`, `dengi`, `marșrutca`, `zareadcă`, `voobșe`) and got no matches. In v2, the 12 of them that could be searched also gave none.
- Banking words are almost absent too: `credit` had 0 matches in v1 and 2 in v2.
- Limit: ordinary words also returned suspiciously few matches, so the search index probably covers only part of each corpus. Other spellings could also be missed.

**Context:** on parliamentary speech, the best fine-tuned model in the [ROMPAR paper](https://arxiv.org/abs/2606.15984) reached 14.88%, and Whisper 18.45%. Expect something nearer that than 3%.

**Verdict:** a good candidate, not a finished solution. Test it on ROMPAR's 643 Moldovan clips and on your own recordings.

## 4. Decision model

### What it is
Input: a message plus a list of options. Output: a probability per option, in one pass, with no generated text.

### Options

| Option | Size | Why | Concern |
|---|---|---|---|
| **A. [Valen-Decision-1.5-0.8B](https://huggingface.co/Valen-Team/Valen-Decision-1.5-0.8B) + LoRA** | 1.74 GB | Apache-2.0, training recipe, "none of these" option | No Romanian results published |
| **B. [GLiNER2.5-multi-Decide](https://huggingface.co/fastino/GLiNER2.5-multi-Decide)** | 1.17 GB | Multilingual, Apache-2.0, simple install | 56.7% on its own English benchmark |
| **C. [BGE-M3](https://huggingface.co/BAAI/bge-m3) + small classifier** | Already on this Mac | Cheapest baseline, trains on a laptop | Fixed list of departments |
| **D. From scratch** | - | Full control | Not realistic in 10 hours |

**Recommendation:** build C first as the baseline, then A. Ship whichever wins.

**Correction to my earlier message:** only Valen's GGUF build is Linux-only. Its [ONNX version](https://valen-team.github.io/docs/valen/onnx/) documents a CPU run on an ARM Mac (about 3.5 GB download). I have not run it.

### Pilot (measured, very small)
BGE-M3 with **no training**, 18 bank requests I invented, 6 departments, each request in four forms:

| Form | Correct | Similarity to the Romanian version |
|---|---|---|
| Romanian | 15/18 | 1.00 |
| Russian | 14/18 | 0.92 |
| Mixed, Russian words in Latin letters | 14/18 | 0.75 |
| Mixed, Russian words in Cyrillic | 16/18 | 0.88 |

- 18 messages are too few to rank these forms. The similarity gap is the clearer signal.
- My Cyrillic versions also used dictionary forms of some verbs, so spelling is not the only difference.
- **The scam-call message went to "card" instead of "fraud" in three of four forms.** That is the costly kind of mistake.
- Speed: about 0.1 s per message on the CPU.

I also tried Valen's free API, but every classification request failed or timed out.

### How to build it
1. Choose 6-10 departments, plus **"none of these"** and **"human"**. Without "none", Valen 0.8B sent an unrelated request to a wrong option at [99.1% confidence](https://arxiv.org/abs/2612.19976).
2. Generate 1,500-3,000 training messages with an open model in four forms: Romanian, Russian, mixed, no diacritics.
3. Run part of them through text-to-speech and speech-to-text, so training includes real transcription errors.
4. Fine-tune with LoRA. Keep all variants of one message in the same split.
5. Fit one temperature per language on separate data. Across 25 models this cut calibration error [from 4.1% to 2.9%](https://arxiv.org/abs/2611.33307).
6. Set the confidence threshold on validation data. Below it, send to a human.

### Cost
- **Reported:** LoRA on a far larger 27B model took a median of [1.03 H100 hours](https://arxiv.org/abs/2611.20191) per task.
- **Estimate:** 1-3 hours per run for 0.8B on an AWS L4 at about $0.80/h. Five runs: **about $4-12**. Colab's free T4 may be enough.
- **Running it:** no per-call fee on your own machine.

### Metrics

| Metric | Why | Starting target (my proposal) |
|---|---|---|
| Macro-F1 | Counts small departments equally | Beat baseline C |
| Recall on "fraud" | Costliest mistake | ≥ 95% |
| Share automated at ≤ 5% error | The business number | ≥ 60% |
| Calibration error (ECE), per language | Is "90% sure" right 90% of the time? | ≤ 5% |
| Same answer across language forms | Fairness between speakers | ≥ 90% |
| Correct "none of these" | Stops confident nonsense | Report it |
| Response time | Live call | < 300 ms |

## 5. Speech-to-text

### Starting points

| Model | Romanian | Russian | Notes |
|---|---|---|---|
| [FraPiz Whisper](https://huggingface.co/FraPiz/whisper-large-v3-turbo-moldovan-romanian) | Moldovan accent | Possibly weakened by Romanian-only tuning | Apache-2.0 |
| [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | Yes | Yes | MIT, 1.62 GB, easiest to tune |
| [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | 12.44% error | 5.51% error | CC BY 4.0. Best family in the ROMPAR paper. |
| [SpeD Parakeet-Ro 110M](https://huggingface.co/gabrielpirlo/SpeD_ParakeetRo_110M_TDT-CTC) | [8.85% error](https://arxiv.org/abs/2511.03361) | No | Apache-2.0, 0.46 GB |

Error rates are reported on the FLEURS read-speech test.

### What the research says
- **Synthetic mixed speech works.** For Catalan-Spanish, a *modest* amount plus the **main language's token** [was best](https://arxiv.org/abs/2507.13875).
- **A little is enough to help.** In Nepali-English, 0.95 h of synthetic speech cut errors at switch points [from 35.9% to 28.8%](https://arxiv.org/abs/2610.30860).
- **Real speech is still better** than synthetic when you have it ([Romanian study](https://arxiv.org/abs/2603.02368)).
- **Do not train on Romanian only.** One [Romanian-English Parakeet](https://huggingface.co/eek/parakeet-tdt-0.6b-ro-en) reportedly went from 13.0% to 53.1% average error on the other languages. Its card is gated, so I saw this only through search.
- **Do not let Whisper auto-detect the language.** On mixed audio it [translated instead of transcribing](https://arxiv.org/abs/2609.35645).

### Techniques that need little real mixed data

| Order | Technique | Evidence | Caution |
|---|---|---|---|
| 1 | **Word list as a Whisper text hint** (`карточка, счёт, перевод, деньги`) | Not tested here | No training needed, so try it first |
| 2 | **Synthetic mixed speech**: Russian words in Romanian sentences, voiced by text-to-speech | [Worked without real mixed recordings](https://arxiv.org/abs/2506.14177) for Singapore's languages | Still test on real people |
| 3 | **Bayesian LoRA** instead of ordinary tuning | [33% fewer errors on mixed words](https://arxiv.org/abs/2606.21990), single languages preserved (English-German) | More work to set up |
| 4 | **Language model corrects the transcript** from several candidates | [Proposed for mixed speech](https://arxiv.org/abs/2310.13013) | Adds delay, can invent words |
| 5 | **Train against similar-sounding wrong words** | [Over 2% lower error](https://arxiv.org/abs/2606.06985) than standard LoRA | Leave for last |

**Changed advice:** in the Bayesian LoRA study, ordinary tuning of a strong model on synthetic speech made both mixed and single-language results *worse*. Other studies above found gains, so compare both methods and keep the winner only if plain Romanian and plain Russian do not get worse.

### How to improve one
1. Measure three models unchanged: FraPiz, original Whisper turbo, Parakeet v3.
2. Write 1,000-2,000 mixed bank sentences in the agreed spelling.
3. Voice them with a model listing both languages: [ZONOS3-Mini](https://huggingface.co/Zyphra/ZONOS3-Mini) or [MOSS-TTS](https://huggingface.co/OpenMOSS-Team/MOSS-TTS-v1.5), both Apache-2.0. Avoid [FraPiz XTTS](https://huggingface.co/FraPiz/xtts-v2-moldovan-romanian) for a product: its Coqui licence is restrictive.
4. Build about 10 hours: 3 h synthetic mixed, 4 h Moldovan Romanian, 3 h Russian.
5. Convert a share to 8 kHz with phone noise, because bank calls sound like that.
6. Try the word-list hint first. Then start with 1-3 h of synthetic mixed speech and compare ordinary LoRA with Bayesian LoRA before using the full 10 h. Reject any model that gets worse on plain Romanian or Russian.

From WorldSpeech, keep only clips with a low `cer` value: its transcripts sometimes include text nobody said, such as speaker names.

### Cost
- **Reported:** FraPiz trained for 5.04 hours (3 epochs over about 56 h of audio). The GPU is not named.
- **Estimate:** 10 h of audio would take about 0.9 h on that GPU, perhaps 2-4 h on an L4. With three runs: **about $5-10**.
- The real cost is people: recording and checking the test set.

### Metrics

| Metric | Why |
|---|---|
| Word and character error rate, speaker-separate test | Standard. Normalise `ş/ș`, `î/â`, case and punctuation first. |
| Error rate on Russian words only | Normal error rate hides this |
| Error at switch points | Where mixed speech fails |
| Errors in amounts, dates, names | One wrong digit matters more than ten filler words |
| **Routing accuracy: transcript vs human text** | Shows which errors matter |
| Speed (processing time / audio length) | Must stay well under 1 |

A Hindi-English voicebot lost about 3 points of F1 to transcription errors ([85.84 vs 82.78](https://arxiv.org/abs/2211.07710)).

## 6. Tokenizer

### What I measured
261 descriptions from `servicii.gov.md`, the same text in three languages:

| Tokenizer | Romanian vs English tokens | Russian vs English tokens |
|---|---|---|
| Qwen3.5 (the base of Valen) | **+46%** | +17% |
| BGE-M3 | +12% | -1% |
| Whisper | +62% | +47% |

18 invented mixed messages, after changing Russian words from Latin to Cyrillic letters:

| Tokenizer | Change in tokens |
|---|---|
| Qwen3.5 | -16% |
| BGE-M3 | -14% |
| Whisper | -12% |

Example in Qwen3.5: `prilojenie` is 4 tokens, `приложение` is 1. `kartocika` is 3, `карта` is 1.

So much of the problem is **spelling**: the model already knows many of these words in Cyrillic.

**Counter-example from the team (measured):** `Am mers eu короче cu маршрутка, am ajuns la magaz, mi-am luat un горчичник`. Cyrillic saved little here (23 vs 25 tokens in Qwen3.5), and similarity to a Romanian translation did not improve (0.68 vs 0.69). Treat the Cyrillic rule as a hypothesis to test on the shared test set, not a proven gain.

### Three levels

| Level | What | Training | Risk |
|---|---|---|---|
| **1. Cleanup layer** | Fix `ş/ș`, restore known Russian words to Cyrillic with a dictionary | None | Low |
| **2. Add 500-2,000 tokens** | Frequent Moldovan words, started from the average of their old pieces | Together with the decision model | Medium |
| **3. New tokenizer** | Replace the vocabulary | Continued pre-training on lots of text | High |

**Recommendation:** Level 1 for the product, Level 2 as a measured experiment, Level 3 only as future work.

**Evidence**
- Ukrainian adaptation cut tokens by [33.5-36.6%](https://arxiv.org/abs/2608.00582) at a fixed vocabulary size, but the authors say model quality still depends on further training.
- The closest case is Roman Urdu, which also has no fixed spelling. There, plain added tokens [beat the more careful method](https://arxiv.org/abs/2606.22478) on the final task.
- [TokAlign++](https://arxiv.org/abs/2605.13429) reports recovery in about 1,000 steps after a vocabulary swap.

**Honest limit:** a routing message is about 15-20 tokens, so saving 15% is worth almost nothing there. Fewer tokens matter for long documents or a chatbot writing answers. For routing, the argument is **accuracy**.

### Cost
- Level 1: no GPU. Level 2: included in the decision model runs.
- Training only a tokenizer file takes minutes on a laptop. Teaching a model to use it is the expensive part.

### Metrics

| Metric | Why |
|---|---|
| Tokens per word: Romanian, Russian, mixed | Main efficiency number |
| Tokens vs the same English text | Easy for a jury to understand |
| Exact round trip (text to tokens to text) | Must be 100% |
| Same word, different spellings: similarity | `kartocika` / `карточка` should be close |
| **Routing accuracy before and after** | Decides whether the change is worth it |
| Romanian and Russian accuracy unchanged | Catches damage |

## 7. Shared test set: do this first

All three plans depend on it.

- **200 messages**, written and recorded by at least 10 people who are **not** in any training data.
- About 70 mixed, 50 Romanian, 50 Russian, 30 unrelated or unclear.
- For each: audio, exact transcript, department, language form.
- Two people label the department separately. Report how often they agree.
- Invented situations only: no real names, card numbers or customer calls. Get written consent for voices.
- Freeze it before training anything.

With 200 messages, an accuracy near 85% has a margin of about ±5 points. Do not claim smaller improvements.

### The end-to-end table to show the jury

| Setup | Routing accuracy |
|---|---|
| Human transcript -> decision model | Upper limit |
| Original Whisper -> untuned model | Before |
| Our speech-to-text -> our decision model | After |
| Closed model on the same messages | Reference |

## 8. Licence risks for a bank

- FraPiz datasets, WorldSpeech and possibly MOROCO are non-commercial. Fine for a hackathon demo, not for a product.
- The FraPiz *model* says Apache-2.0, but its training recordings have rights reserved. Ask the authors at Moldova State University. They could also be partners.
- Cleaner base: Common Voice, MInDS-14, MASSIVE, your own recordings, synthetic speech from Apache-2.0 models.

## 9. Open decisions

| Question | Default if nobody objects |
|---|---|
| How to spell Russian words? | Cyrillic for Russian words; Latin for words with Romanian endings |
| Bank product or demo only? | Demo, with a "clean licence" path described |
| Phone audio or microphone? | Test both, demo on a microphone |
| Who works on what? | One person per technique, everyone records the test set |

## 10. Not verified

- No speech model was run on Moldovan audio.
- No decision model was run on Moldovan text; the pilot used an embedding model.
- The invented mixed messages need review by native speakers.
- GPU times for your runs are estimates.
