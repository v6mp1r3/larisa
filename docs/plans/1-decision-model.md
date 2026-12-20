# Plan 1: decision model

> **What happened (20 December 2026): first the baseline, then our own model.** The baseline (frozen BGE-M3 + logistic regression) got 83% on exact text and 80.5% from speech, and lost the [benchmark](../../benchmark/README.md) against large models. So we trained the upper half of BGE-M3 ourselves, with the open model Qwen3.6-27B as the teacher: [router/teach/](../../router/teach/README.md). Right department now: **94%** on exact text, **93%** from speech, **31 of 40** on real messages, about 20 ms per message. The baseline stays as a backup. GLiNER and Valen were not trained. The Tune and Test sets with new people were not collected. The text below is the original plan.

**Goal:** a text message in Romanian, Russian or a mix goes to one of 8 departments, with a probability. Unsure cases go to a human.
**Time:** 10 hours. **Cost:** free on Colab, or about $1-5 on an AWS L4 (estimate).
**Done when:** `route(text)` runs offline on the Mac and beats the baseline on the Tune set.

## Which model

| Order | Model | Why |
|---|---|---|
| 1. Baseline | [BGE-M3](https://huggingface.co/BAAI/bge-m3) + logistic regression | Already on the Mac. Trains in minutes. |
| 2. Main | [GLiNER2.5-multi-Decide](https://huggingface.co/fastino/GLiNER2.5-multi-Decide), 287M | Multilingual, Apache-2.0, simple training, made to run on a CPU |
| 3. Only if time is left | [Valen 0.8B](https://huggingface.co/Valen-Team/Valen-Decision-1.5-0.8B) | Stronger idea, harder to deploy |

**Change from the research file:** GLiNER now comes before Valen. Reading Valen's setup showed three problems for a 10-hour project:
- its recipe expects an NVIDIA GPU with BF16, which Colab's free T4 does not support in hardware;
- its export tool asks for image and video validation files, even for text-only use;
- it pins its own library versions, so it needs a separate environment.

## Steps

### Hours 0-1: baseline
1. Create the environment: `pip install "gliner2[train]" sentence-transformers scikit-learn`.
2. Take the 115 labelled lines from the [recording file](../recording/moldovan-texts-to-read.md): all sections except TALK and LONG-08.
3. Turn each into a BGE-M3 vector and fit a logistic regression.
4. Wrap it in `route()` so the other plans can start using it.

**Reference point:** with no training at all, BGE-M3 got 14-16 of 18 invented messages right, over 6 departments.

### Hours 1-3: training data
1. Use an open model on NVIDIA Build, for example Qwen4-35B-A3B. Send no real customer data.
2. Generate about **60 situations per department**, 480 in total.
3. Write each situation in four forms: Romanian, Russian, mixed, and mixed without diacritics. That gives about 1,900 messages.
4. For NONE, include near misses such as insurance, a phone operator or another bank.
5. For FRAUD, include calm messages that never say "fraud".
6. Give all forms of one situation the same `group_id`, and **split by group**: 85% train, 15% validation.
7. A native speaker reads 100 random lines. If more than 10 sound wrong, fix the prompt and generate again.

Prompt skeleton:

```text
You write messages that customers in Moldova say to a bank by phone.
Situation: {situation}. Department: {department}: {description}.
Write the SAME message in 4 forms: ro, ru, mixed, mixed_nodiacritics.
In the mixed forms: Romanian grammar, 1-4 Russian words, as people really talk.
Russian words in Cyrillic. Russian words with Romanian endings in Latin.
Numbers as words. No names, card numbers or bank names. 5-30 words.
Style examples: {5 random lines from the recording file}
Return JSON with the keys ro, ru, mixed, mixed_nodiacritics.
```

### Hours 3-6: train GLiNER
One line of training data:

```json
{"input": "Короче, am uitat пин-код", "output": {"classifications": [{"task": "department", "labels": ["CARD", "CREDIT", "TRANSFER", "APP", "FRAUD", "ACCOUNT", "HUMAN", "NONE"], "true_label": ["CARD"], "label_descriptions": {"CARD": "Lost, blocked, swallowed or new bank card"}}]}}
```

Give a description for all 8 labels. Training, following the [official guide](https://github.com/fastino-ai/GLiNER2/blob/main/tutorial/9-training.md):

```python
from gliner2 import AutoExtractor
from gliner2.training.trainer import ExtractorTrainer, TrainingConfig

model = AutoExtractor.from_pretrained("fastino/GLiNER2.5-multi-Decide")
config = TrainingConfig(output_dir="out/router", num_epochs=5, batch_size=16,
                        encoder_lr=1e-5, task_lr=5e-4, fp16=True,
                        eval_strategy="epoch", save_best=True)
ExtractorTrainer(model, config).train(train_data="train.jsonl", eval_data="val.jsonl")
```

I have not run this code. Do a run on 50 lines first. Check the exact argument names against the guide, and check that `classify_text` returns a probability for **every** label, because the thresholds need them.

Run `normalize()` from plan 3 on the data before training **and** in the live demo.

**Checkpoint at hour 6:** compare with the baseline on the Tune set, human transcripts. If GLiNER is not better, ship the baseline and say so.

### Hours 6-8: probabilities and safety
1. Fit one temperature on the Tune set. Sixty messages are too few for one per language.
2. Choose the lowest threshold that keeps errors among automatic answers at or below 5%. Below it, `action = "human"`.
3. **Fraud rule:** if the probability of FRAUD is above a low limit (start at 0.20), send to the fraud team even when another label is higher.
4. Run the Tune audio through plan 2. If routing drops by more than 5 points, add typical transcription mistakes to the training data and train once more.

### Hours 8-10: final test
1. Freeze the model, `normalize()` and the thresholds.
2. Run the Test set **once** and fill in the table in the [shared rules](README.md).
3. Run the closed model on the same transcripts. Use only invented messages.

## Metrics

| Metric | Target (my proposal) |
|---|---|
| Macro-F1 | Better than the baseline |
| Fraud caught | At least 24 of 25 |
| Sent automatically with at most 5% errors | At least 60% |
| Same answer for the Romanian, Russian and mixed form | At least 90% |
| NONE recognised | Report it |
| Time per message on the Mac | Under 300 ms |

For comparison, Valen 0.8B reports [61.4% automatic with 3.45% errors](https://valen-team.github.io/docs/valen/calibration/) on an English banking test.

## Risks

| Risk | Answer |
|---|---|
| Generated messages do not sound like real people | Native check at hour 3; Tune and Test are human-made |
| Confident but wrong | NONE label, threshold, fraud rule |
| Two problems in one message | FRAUD wins; otherwise the first request |
| Training fails | The baseline from hour 1 is already connected |
