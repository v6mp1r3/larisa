# Handoff: train a stronger Jev-style model from decider-4b

Written on 20 December 2026. Read this first, then [Agent.md](../../Agent.md). Work on the branch `jev-decider-4b`; `main` holds the website.

## 1. The goal in short

Larisa is an offline bank assistant for people in Moldova, who mix Romanian and Russian. A message comes in and a decision model picks the department.

We want a **Jev-style model**: you give it a text, a question and any options, and it gives a probability for every option in one step, without writing. Same input and output as Perplexity's `pplx-decider`. It must run offline on a Mac with 32 GB.

**Your job:** fine-tune [Mapika/decider-4b](https://huggingface.co/Mapika/decider-4b) with LoRA on Google Colab, bring the adapter home, and compare it with the table below.

## 2. Start here

1. Open `router/decider4b/colab.ipynb` in Google Colab. Runtime > Change runtime type > GPU. Take the best one you have: L4 or A100 if possible, otherwise T4.
2. Upload `router/decider4b/run.py` and the three files in `router/decider4b/data/` to `/content`.
3. Run the cells in order. The trial cell first: look for `NaN`, out of memory, and the seconds per step.
4. Train, then download `decider4b_result.zip`.
5. Unpack it into `out/decider4b/` in the project.

**Compare the result:**

```bash
mkdir -p out/bench/system_one && cp benchmark/results/system_one/*.jsonl out/bench/system_one/
cp out/decider4b/before.jsonl out/bench/system_one/decider-4b-before.jsonl
cp out/decider4b/after.jsonl out/bench/system_one/decider-4b-moldovan.jsonl
.venv/bin/python -W ignore -m benchmark.score_system_one
```

`before` is the model as Mapika published it, `after` is ours. That answers two questions: is decider-4b already good, and did our training help?

## 3. What counts as success

| Test | Must reach | Good |
|---|---|---|
| Bank, 115 mixed phrases | 108 (our current model) | 112 |
| Town hall, 64 requests, never trained on | 55 (Liquid d1-2B) | 60 |
| 40 real messages (only on the main Mac) | 30 (our current model) | 35 |
| Scams caught in the 115 phrases | 15 of 16 | 16 |

If it does not reach the first column, keep the current model on the website and say so. The test files are for the **final** comparison: choose settings with the `never trained on` numbers that `run.py` prints, not with the test.

## 4. Where we stand

Same messages and same instructions for everyone. Details: [benchmark/](../../benchmark/README.md).

| Model | Size | Bank mixed /115 | Romanian /115 | Russian /115 | Real /40 | Town hall /64 | Voice commands /150 | BANKING77 /154 | Time |
|---|---|---|---|---|---|---|---|---|---|
| **Current model on the website** (`router/own.py`) | 0.57 B | **108** | 106 | 108 | **30** | cannot | cannot | cannot | 16 ms |
| Our Jev-style model (`router/system_one.py`), after 50 + 18 minutes | 0.57 B | 104 | 102 | 104 | 24 | 48 | 97 | 120 | 65 ms |
| **Qwen3.6-27B read in one step** (`teacher.py`), offline on the Mac | 27 B | **112** | running | running | **37** | **63** | running | running | 3 to 4.5 s |
| Perplexity pplx-decider-v1.3, hosted by NVIDIA | 27 B | 112 | 113 | 113 | 38 | 63 | 135 | 144 | 533 ms |
| Liquid AI d1-2B, on the Mac | 1.9 B | 91 | 86 | 92 | 19 | 55 | 99 | 139 | 278 ms |
| Fastino GLiNER2.5-multi-Decide, on the Mac | 0.29 B | 71 | 69 | 68 | 20 | 32 | 81 | 92 | 54 ms |
| decider-4b as published / after training | 4.2 B | to do | to do | to do | to do | to do | to do | to do | |

The current model can only choose between the 8 bank departments. That is why we want a Jev-style one.

**On this branch the website already uses our Jev-style model** to choose the department, and the current model decides about fraud (`router/route.py`). Alone, the Jev-style model missed a scam. `DECISION_MODEL=own` switches back. Replace `router/system_one.py` with decider-4b only if it beats the table, and keep the fraud guard until it finds as many scams.

## 5. What we learned

- **Our small Jev-style model has reached its limit.** It was best after 32 of 50 minutes. 18 more minutes with smaller steps helped general questions (voice commands 88 to 97) but not bank departments. It needs a stronger starting model or more varied examples.
- **Yes/no questions were its weak point:** 67% on new places, when always giving the most common answer gets 60%.
- **Reading options one by one** made the order of options irrelevant (0 of 179 answers changed). decider-4b reads them as a list (A), (B)..., so `run.py` shuffles them in training. Measure how often the order changes its answer.
- **Qwen3.6-27B is the best teacher we have,** and it runs offline. See step 1 in the next section.
- Training from more places matters more than more bank messages: those are easy already.

## 5b. Other places to train

- **Kaggle:** gives two free T4 cards after a phone check, which only the account owner can do. Set Accelerator to GPU T4 x2 and Internet on, then use the same files.
- **A Mac with 32 GB:** possible with Apple's MLX, about 2 to 2.5 hours for 8,000 examples, including the 8.4 GB download (estimate from a speed test on random weights: 0.8 to 1.3 s per example). `mac/fast_delta.py` is needed: it computes the linear attention for all words at once. Without it, 4 steps did not finish in 6 minutes. `mac/check.py` proves that results and gradients are the same. The training loop for MLX still has to be written: copy the prompt, the loss and the checks from `run.py`.
- **NVIDIA Build** only runs models. Training goes through Brev, which needs prepaid credits.

## 6. If the first result is not good enough, in this order

1. **Better answers to learn from.** The answers for the 56 other places come from Claude Haiku. Let `teacher.py` (Qwen3.6-27B) judge the same questions and use its probabilities. They are finer than Haiku's round numbers, open (Apache 2.0) and offline. The 5,168 questions about other places take roughly 4 to 6.5 hours on the Mac.
2. **More variety:** more places and more yes/no and scale questions, about half of them with the answer "yes".
3. **Settings:** `--lr 5e-5` if it gets worse early, `--rank 64` on a large GPU, more `--minutes` while the held-out numbers still rise.
4. **decider-2b** (`--model Mapika/decider-2b`) if 4B does not fit or is too slow.

## 7. How the training works

- **Prompt:** exactly the one decider-4b was trained with: `Context`, `Question`, `Options` (A), (B)..., `Answer: (`. The probability of each letter is read in one step.
- **Loss:** the teacher's full probabilities (cross-entropy), plus a Brier term, plus a ranked score for scales. From Valen-Decision-1.5 (arXiv 2612.19976).
- **Sometimes the right option is missing** and the answer is "none of these" (ZeroPoint, arXiv 2611.12992). **Options have many names** (Ru-Jev, arXiv 2611.08439). Full probabilities from a teacher, shuffled options: Autotrust JEV model card. Shared scoring and confidence correction: S. Raschka, "Language Models for Text Classification: From Bag-of-Words to Jev".
- **The best version is kept** by the distance to the teacher on held-out questions, then one temperature per question type is fitted.

| File in `data/` | Rows | What |
|---|---|---|
| `train.jsonl.gz` | 15,998 | bank messages (judged by Qwen3.6-27B), other places (written and judged by Claude Haiku 5.5), BANKING77 and Romanian MASSIVE training sets |
| `held.jsonl.gz` | 1,481 | 363 bank messages and 7 whole places that are never trained on |
| `test.jsonl.gz` | 713 | our benchmark without the 40 real messages. Answers are in `benchmark/answers.json` |

A row: `q` question, `o` options, `t` message (already cleaned with `cleanup/normalize.py`), `p` probabilities, `k` type (`choice`, `noul` = yes/no, `score` = scale). `pack.py` builds the files again.

## 8. What is checked and what is not

- **Checked** on a tiny copy of the model: the script runs from start to end, saves and loads, padding does not change answers, and the same code learns examples by heart down to the lowest possible error. `local.py` runs on a Mac.
- **Not checked:** the real 4B model on any GPU. Our free Colab had no GPU left. Memory and speed on a T4, and whether `flash-linear-attention` installs there, are open. The trial cell shows all three.
- A T4 has no bfloat16. The script then uses float16. If you see `NaN`, use an L4 or A100.

## 9. Files that are not in git

GitHub is for code. Copy these by AirDrop or USB from the folder `Larisa_handoff`. `CHECKSUMS.txt` lists the sha256 of each.

| File | Goes to | Needed for |
|---|---|---|
| `models/router_own_model.safetensors` (302 MB) | `router/own/model.safetensors` | the website |
| `models/system_one_model.safetensors` (307 MB) | `router/system_one/model.safetensors` | our Jev-style model, used by the website on this branch |
| `models/ro_RO-raluca-high.onnx` and `.onnx.json` (114 MB) | `backend/tts_models/` | Larisa's voice |
| `Larisa_Explained.html` | anywhere | the whole project explained with pictures |

**Nothing from this folder is needed for the Colab training.** The speech models we trained are already in git (`speech/joint/`). The public base models are downloaded from Hugging Face: `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3`, `openai/whisper-large-v3-turbo`, `FraPiz/whisper-large-v3-turbo-moldovan-romanian`, and for the teacher `unsloth/Qwen3.6-27B-GGUF` (Q4_K_M, 16.8 GB).

## 10. Rules

- **Never commit or upload:** the 40 real messages, voice recordings, `.env`, API keys. The 40 real messages stay on the main Mac: send the adapter back and run `local.py --benchmark` there.
- **No AI co-author** and no "Generated with" line in commits.
- **Do not change `cleanup/`** without training again: the current models refuse to load if the cleaner changed.
- **Say it openly:** Claude Haiku wrote part of the training examples. The organisers allowed this. The sentence in README.md that says we do not depend on a closed model is not true for this model.
- decider-4b, Qwen and BGE-reranker are Apache 2.0, BGE-M3 is MIT. MASSIVE and BANKING77 are CC BY 4.0.
- Report bad results too.
