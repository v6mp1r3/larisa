# Training messages for the decision model (plan 1)

**Two files** (20 December 2026):

- `messages.jsonl`: our 1,920 messages, described below. With them the first router went from 76% to 83% right.
- `teacher.jsonl`: 3,063 messages with the probabilities that Qwen3.6-27B gave to all 8 departments, used to train our own
  decision model (94%). It holds 1,633 messages written by Qwen, 480 of our situations, 800 real questions from
  [BANKING77](https://github.com/PolyAI-LDN/task-specific-datasets) (PolyAI, CC BY 4.0) and 150 requests from
  [MASSIVE](https://github.com/alexa/massive) (Amazon, CC BY 4.0). Rows with `"used": false` are too close to a test message
  and are not trained on. Details: [router/teach/](../router/teach/README.md).

`messages.jsonl`: one JSON object per line, `{"group_id", "form", "department", "text"}`.
The forms are `ro`, `ru`, `mixed`, `mixed_nodiacritics`. **Split by `group_id`**, not by line.
The text is raw: run `cleanup/normalize.py` on it before training.

All situations are invented (`situations.txt`, written with an AI assistant). The messages come from
**two sources**, listed per situation in `sources.csv`:

- 186 situations: `qwen/qwen4-35b-a3b`, an open model on NVIDIA Build, as plan 1 asks.
- 294 situations: Claude Haiku, a closed model, after NVIDIA started answering HTTP 429.

The mixed form of 16 situations was rewritten by Claude Sonnet to fix errors. Say this when
presenting: the training data is not only from an open model. All text is raw, without `normalize()`.
A team member reviewed 100 random lines (`check.py`, seed 1) and accepted them. The other lines
were not reviewed.

In every odd-numbered situation, `mixed` has at least one Russian word with a Romanian ending
(`pogasesc`, `am perevedit`). `mixed_nodiacritics` is made from `mixed` by code (`latin.py`):
Latin letters only, lower case, with randomly chosen chat spellings of the Russian words.

## Run

The key comes from `NVIDIA_API_KEY`. To set it, open `.env` in the project folder in an editor
and put one line in it:

    NVIDIA_API_KEY=your-key-from-build.nvidia.com

Never commit that file. Then:

    set -a; source .env; set +a
    python3 data/generate.py --sample   # 5 situations to look at
    python3 data/generate.py            # everything, about 15-30 minutes (estimate)
    python3 data/check.py               # checks, plus 100 random lines in review.txt
