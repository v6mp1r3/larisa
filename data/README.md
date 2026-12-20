# Training messages for the decision model (plan 1)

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
