# How our decision model was trained

Our model learns from a larger **open** model, Qwen3.6-27B (Apache 2.0), which ran offline on the same Mac. Qwen is the teacher. It is not needed afterwards.

| Step | Script | What happens | Time on an M1 Pro |
|---|---|---|---|
| 1. Write | `write.py` | Qwen writes 1,633 invented messages: 8 departments, 112 topics, 3 styles | about 45 minutes |
| 2. Judge | `judge.py` | Qwen gives 3,063 messages a probability for all 8 departments | 42 minutes |
| 3. Train | `train.py` | the top 12 of 24 layers of BGE-M3 and the decision layer learn those probabilities | 4 minutes |

Step 3 makes `router/own/model.safetensors` (the copy in the repository is stored with Git LFS). It needs nothing but this repository and the cached BGE-M3. It reads `data/messages.jsonl` and `data/teacher.jsonl`:

```bash
.venv/bin/python -W ignore -m router.teach.train --dry-run   # 108 of 115 phrases right, as in the demo
```

## What it learned from

| Source | Judged | Used | Written by |
|---|---|---|---|
| Our situations, four forms each | 480 | 324 (1,296 messages) | Claude Haiku 294, Qwen4 35B 186 situations |
| Qwen's messages | 1,633 | 1,417 | Qwen3.6-27B |
| BANKING77, real questions in English | 800 | 697 | bank customers ([PolyAI](https://github.com/PolyAI-LDN/task-specific-datasets), CC BY 4.0) |
| MASSIVE, everyday requests in Romanian | 150 | 150 | [Amazon](https://github.com/alexa/massive), CC BY 4.0 |

Messages too similar to any test message were left out (similarity 0.80 or more), so the tests stay honest.

- **Why probabilities and not only answers:** the model also learns when to doubt. Qwen itself was less than 95% sure about a third of the messages.
- **Why judge Qwen's own messages:** only 80% of them really fit the department it was asked to write about.
- **Messy copies:** half of the time a message is shown as people type it: Russian words in Latin letters, glued words, missing letters (`messy()` in `train.py`). These habits are general ones, but they were written after we had seen the 40 real messages.
- **Confidence:** a tenth of the messages is kept apart to correct the probabilities ("temperature") and to choose the limit, 0.85. Above it the model disagrees with the teacher at most 2% of the time.

## The four versions we compared

The winner rule was fixed before training: most right answers on phrases and speech together. Two runs of each, averaged.

| Trained on | 115 phrases | 115 speech | 40 real | Fraud in phrases |
|---|---|---|---|---|
| Before: only the last layer, our messages | 95 | 93 | 23 | 16 of 16 |
| 1. Our messages, our labels | 98 | 97 | 26 | 16 of 16 |
| 2. Our messages, Qwen's probabilities | 97 | 97 | 27 | 16 of 16 |
| **3. Plus Qwen's messages and the public questions** | **109** | **107** | **32** | 16 of 16 |
| 4. Only open sources, nothing written by Claude | 105 | 103 | 31 | 13 of 16 |

The first row is the old design without the messages that are too similar to a test, like the others. The demo uses one run of version 3 (108, 107 and 31), because averaging two runs needs twice the memory. Version 4 can be trained with `--open-only`. It is the cleanest choice if no closed model may be involved, but it misses more fraud.
