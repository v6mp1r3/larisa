# Plan 3: tokenizer and text cleanup

> **What happened (20 December 2026): cleanup done, token experiment skipped.** `normalize()` knows 543 spellings. When Russian words are typed in Latin letters, routing goes from 85% to 91% with our decision model (74% to 80% with the first router). On 40 real messages it changed nothing: the list is too small. Numbers: [cleanup/results.md](../../cleanup/results.md). The text below is the original plan.

**Goal:** the same word should reach the model in the same form, however it was written or transcribed.
**Time:** 10 hours, including assembling the demo. **Cost:** $0, or under $2 for the optional experiment (estimate).
**Done when:** `normalize(text)` is used by plan 1, and its effect on routing has been measured.

## What we build, and what we don't

| Level | What | Decision |
|---|---|---|
| 1 | Cleanup function before the tokenizer | **Build it** (hours 1-3) |
| 2 | Add 500-2,000 Moldovan words to an existing tokenizer | **Experiment** (hours 3-6) |
| 3 | New tokenizer from zero | **No.** The model would have to relearn its vocabulary on a huge amount of text. |

Each model keeps its own tokenizer. Speech-to-text passes **text** to the decision model, never tokens.

## Starting point (measured)

On the 136 recording texts (1,713 words):

| Tokenizer | Tokens per word | Per Cyrillic word | Per Latin word | Text restored exactly |
|---|---|---|---|---|
| Qwen3.5 (used by Valen) | 1.61 | 1.44 | 1.35 | 136/136 |
| BGE-M3 (baseline) | 1.48 | 1.41 | 1.18 | 136/136 |
| Whisper | 2.04 | 1.95 | 1.69 | 136/136 |

The first column includes punctuation. All three can already read mixed text. The open question is whether cleanup improves **routing**.

## Steps

### Hours 0-1: measurement script
For any text file and any tokenizer, print: tokens per word, the split between Cyrillic and Latin words, and exact round trip. Add the tokenizer of GLiNER, the main model in plan 1. Save the numbers before changing anything.

### Hours 1-3: cleanup function
In this order:
1. Unicode NFC. Replace `ş ţ` with `ș ț`.
2. Remove extra spaces. Keep case and punctuation.
3. Replace known Russian words written in Latin with Cyrillic: `kartocika`, `cartocica` -> `карточка`.
4. Leave everything else alone, including Russian words with Romanian endings.

**The word list (about 300 words)**
- Start from the 281 different Cyrillic words in the recording texts.
- Each teammate adds the Latin spellings they would type in a chat.
- Add everyday words from Wiktionary's list of [Romanian words borrowed from Russian](https://en.wiktionary.org/wiki/Category:Romanian_terms_borrowed_from_Russian).

**Safety check, required:** never convert something that is also a normal Romanian word. Compare the list with a plain Romanian text, such as the `servicii.gov.md` descriptions, and remove every match. Match whole words only.

```python
assert normalize("Mi s-a blocat kartocika") == "Mi s-a blocat карточка"
assert normalize("Vreau să închid contul.") == "Vreau să închid contul."   # unchanged
assert normalize(normalize(text)) == normalize(text)                      # safe to run twice
```

**Deliver at hour 3**, because plan 1 trains on cleaned text.

### Hour 3: does it help?
Run the Tune set through the routing baseline with and without cleanup. Also write 50 messages in three spellings each (Cyrillic, Latin, no diacritics) and count how often all three get the same department.

**Checkpoint:** keep step 3 of the cleanup only if routing does not get worse and agreement between spellings improves. Steps 1 and 2 stay in any case.

This is a real question, not a formality. Cyrillic cut tokens by 12-16% on my 18 messages, but barely helped on the team's own example sentence.

### Hours 3-6: optional token experiment
Stop after 3 hours, whatever the result.

1. Count frequent words in the plan 1 **training** data that BGE-M3 splits into 3 or more pieces. Take up to 500.
2. Add them as whole words:

```python
from tokenizers import AddedToken
ids = {w: tok(w, add_special_tokens=False)["input_ids"] for w in words}   # old pieces, BEFORE adding
tok.add_tokens([AddedToken(w, single_word=True, normalized=False) for w in words])
model.resize_token_embeddings(len(tok))
emb = model.get_input_embeddings().weight.data
for w, pieces in ids.items():
    emb[tok.convert_tokens_to_ids(w)] = emb[pieces].mean(0)               # start from the average
```

3. Fine-tune BGE-M3 for routing twice, with the same data, seed and number of steps: once with the new tokens, once without. The new rows must be trainable.
4. Compare both on the Tune set.

I have not run this code. Check the round trip afterwards: added tokens can change the spaces around words.

**What to expect:** fewer tokens, and perhaps no accuracy gain. In [Roman Urdu](https://arxiv.org/abs/2606.22478), a language with the same spelling problem, the simple way of adding words beat the careful one on the final task. "We tested it and it did not help" is a valid, honest result for the jury.

### Hours 6-8: assemble the demo
1. Connect `transcribe -> normalize -> route` behind one simple page: record button, transcript, department, confidence, "send to a human".
2. Add a button to correct the transcript by hand. It saves the demo if the room is noisy.
3. Turn Wi-Fi off and run 10 messages.

### Hours 8-10: final test
Help run the Test set once, fill in the table in the [shared rules](README.md), then rehearse.

## Metrics

| Metric | Target (my proposal) |
|---|---|
| **Routing accuracy with and without cleanup** | Not worse |
| Same department for all spellings of a message | At least 90%, and better than without cleanup |
| Normal Romanian words changed by mistake | 0 on the `servicii.gov.md` text |
| Tokens per word on mixed text | Lower than the starting point |
| Text restored exactly after tokenizing | 100% |
| Plain Romanian and plain Russian routing | Not worse |

## Risks

| Risk | Answer |
|---|---|
| A Russian-looking word is really Romanian | Safety check; when unsure, leave the word out |
| Plan 1 trains on text cleaned differently from the live demo | One shared function, imported by both |
| The token experiment eats the demo time | Hard stop at hour 6 |
| The jury asks "where is your own tokenizer?" | Show the measurements: spelling was the cheaper fix, and here is the test of the alternative |
