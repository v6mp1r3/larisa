# Results so far

Draft for the pitch, 19 December 2026. Everything here was measured by us, on a MacBook with M1 Pro (32 GB), offline. Training ran on a free Colab GPU.

**Not final:** the test on 200 real messages from new people has not been done. Do not call any number below "the final accuracy".

## What we built

A person speaks in Romanian mixed with Russian. The system writes it down, picks one of 8 bank departments, and passes the message to a human when it is not sure. No internet and no paid service while running.

## 1. Routing: does the message reach the right department?

| Setup | Right department | Fraud caught | Tested on |
|---|---|---|---|
| Exact text, no training | 59% | | 115 written messages |
| Exact text, first version | 76% | 13 of 16 | same |
| Exact text, with 1,920 generated messages | **83%** | 16 of 16 | same |
| Speech, best single existing model | 64% | 23 of 32 | 229 recordings, 2 voices |
| Speech, our system, voices kept apart | **74%** | 30 of 32 | same |
| Speech, our system, **a voice never used for anything** | **75%** | 14 of 16 | 115 recordings, third voice |

On the never-used voice, half of the messages were handled automatically, with 4 mistakes in 58. The rest went to a human.

**Real text, not written by AI:** on 58 random critical reviews of Moldovan bank apps (App Store, public), the router was right on 50. It was sure about 37 of them and made no mistake there. Almost all reviews are about apps, so always answering "app" would score 51. This shows it copes with real **Romanian and Russian** as people write it. It says nothing about mixed speech: no review mixes the two alphabets, and only about 12 of 468 Romanian reviews contain a Russian-origin word, mostly swearing. Labels: one person's judgement (Claude), set before seeing the answers.

## 2. Transcript: how many words are wrong?

| Setup | Mixed speech | Plain Moldovan Romanian |
|---|---|---|
| Original Whisper | 76% | 18% |
| FraPiz (Whisper tuned on Moldovan lessons) | 45% | 25% |
| Our merge of two models | 35% (40% on the third voice) | 25% |
| Whisper trained by us, first test (second voice, unseen phrases) | 37% (original Whisper: 74%) | 17.4% (original: 21.5%, on 150 clips) |

Mixed speech: 408 recordings, 3 voices; the merge was measured on 271 of them. Plain Romanian: 643 clips from the Moldovan Parliament.

## 3. Cost

| | |
|---|---|
| Training | Free Colab GPU |
| Running | One laptop, no fee per call |
| Time per message | 1 to 2.5 seconds after the person stops speaking |

## What we must say openly

- Every phrase was **read aloud** from a list. Free speech will be harder.
- Three voices are few.
- The phrases and the situations behind the training messages were written with AI. 294 of the 480 situations were worded by a closed model (Claude Haiku), and 16 were corrected by Claude Sonnet. The organisers allowed this.
- FraPiz was trained on non-commercial recordings, so the current demo is not ready for a commercial bank product.
- Differences of a few points between setups are not proof.

## Still to do

- [ ] 60 messages in people's own words, for choosing settings
- [ ] 200 messages from at least 10 new people, for the one final test
- [ ] A closed model on the same 200 messages, for comparison
- [ ] Final numbers for the trained Whisper
