# Plan 2: speech-to-text

> **What happened (20 December 2026): done, with changes.** We trained two models instead of one, with ordinary LoRA (rank 16) on the writing layers and the top 8 listening layers, plus plain Romanian clips against forgetting. They write together, piece by piece. Words wrong on mixed speech: **14.8%**, from 42.8%. Plain Romanian did not get worse: 14.7%, from 24.8%. The final Test set with new people was not collected. Numbers: [speech/results.md](../../speech/results.md). The text below is the original plan.

**Goal:** turn mixed Romanian-Russian speech into text that keeps the words needed for routing.
**Time:** 10 hours. **Cost:** free on Colab T4 if it is enough, or about $5-10 on an AWS L4 (estimate).
**Done when:** `transcribe(wav)` runs offline on the Mac, and the choice of model is backed by numbers.

## The main risk

Ordinary fine-tuning on synthetic mixed speech can **ruin** a good model. In an [English-German study](https://arxiv.org/abs/2606.21990) with Whisper large-v3-turbo:

| Method | Result |
|---|---|
| Ordinary LoRA | Errors on plain German rose by up to 418% |
| Bayesian LoRA | 33% fewer errors on mixed words; plain German and English stayed close to the original |

So: measure first, train carefully, and be ready to ship an untrained model.

## Steps

### Hours 0-1: set up
1. Download the three candidates: [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) (1.6 GB), [FraPiz](https://huggingface.co/FraPiz/whisper-large-v3-turbo-moldovan-romanian) (3.2 GB), [Parakeet v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) (2.5 GB).
2. Connect original Whisper to `transcribe()` so the demo has something working.
3. Fix the settings: for Whisper always `language="ro"`, `task="transcribe"`. With automatic language detection, Whisper was seen [translating mixed speech](https://arxiv.org/abs/2609.35645).

### Hours 1-3: measure before training

| Test audio | What it shows |
|---|---|
| Your mixed recordings | The real goal |
| [ROMPAR](https://huggingface.co/datasets/avramandrei/rompar) test clips marked `moldavian` (643) | Moldovan accent |
| 100 clips of [MInDS-14 `ru-RU`](https://huggingface.co/datasets/PolyAI/minds14) | Russian banking speech by phone |

ROMPAR marks cut-off word endings with brackets (`servi[ciului]`). Remove the bracketed part before scoring.

Then try a **word hint**, which needs no training. Whisper accepts a short text prompt (up to 224 tokens):

```text
Client la bancă: карточка, счёт, перевод, деньги, приложение, пароль, взнос, выписка, срочно, короче.
```

Test it on silence too, because hints can make Whisper invent words.

**Checkpoint at hour 3:** choose the model with the fewest errors on **mixed** recordings. If its transcripts route almost as well as human ones (within 5 points), **skip training** and spend the time on the demo and noise tests.

### Hours 3-5: training audio

| Part | Amount | Source |
|---|---|---|
| Synthetic mixed | About 3 h, 2,000+ **different** sentences | Messages from plan 1, voiced by [ZONOS3-Mini](https://huggingface.co/Zyphra/ZONOS3-Mini) with its built-in voices |
| Real mixed | 13 minutes per person | Your recordings |
| Plain Romanian | About 1.5 h | Common Voice, plus FraPiz clips for the demo only |
| Plain Russian | About 1.5 h | Common Voice |

- **Text variety matters more than voices.** In the same study, 6,535 sentences in one voice helped more than 58 voices reading 117 sentences. Your recordings repeat 136 texts, so they cannot replace the synthetic part.
- Before making 3 hours, listen to 20 clips. Try both `ro` and `ru` as the voice language and keep the better one.
- Delete clips that are empty, cut or repeating.
- Convert a third of the clips to phone quality:

```bash
ffmpeg -i in.wav -ar 8000 -c:a pcm_mulaw phone.wav && ffmpeg -i phone.wav -ar 16000 -ac 1 -c:a pcm_s16le out.wav
```

### Hours 5-8: train
1. Keep 2 of your speakers out of training, for validation.
2. **First choice: Bayesian LoRA** with the [authors' code](https://github.com/enesyugan/continual-asr), script `whisper/train_bnnlora.py`. Give setup **one hour at most**: it contains CUDA extensions that may be hard to build. The repository shows no licence, so use it for the demo and ask the authors before a product.
3. **Backup: gentle LoRA.** Small rank (8), low learning rate, all the plain Romanian and Russian clips mixed in, and a check every 200 steps. Then blend the result with the original model (for example 30%, 50%, 70%) and keep the best blend. This backup is my suggestion, not from the study.
4. Start with 1 hour of synthetic audio. Add more only if validation improves.

**Checkpoint at hour 8:** use the trained model only if **all three** are true. Otherwise ship the hour-3 winner.
- Fewer errors on Russian words in mixed speech.
- Plain Romanian is at most 1 point worse.
- Plain Russian is at most 1 point worse.

### Hours 8-10: run it on the Mac
1. Convert the winner to a format that is fast on Apple Silicon, such as MLX for Whisper.
2. Compare 20 transcripts before and after conversion.
3. Test with the demo microphone in a noisy room.
4. Run the final Test set once, together with plan 1.

## Metrics

| Metric | How | Target (my proposal) |
|---|---|---|
| Word error rate: `ro`, `ru`, `mixed` | `jiwer`, after the same cleanup on both sides | Better than original Whisper on `mixed` |
| **Errors on Russian words** | Only words written in Cyrillic in the reference | At least 20% fewer than original Whisper |
| Lenient word error rate | Convert Cyrillic to Latin on both sides first | Report it next to the strict one |
| **Routing lost to speech errors** | Routing on human text minus routing on our transcript | At most 5 points |
| Invented text on silence | 10 silent clips | 0 |
| Time for a 5-second message on the Mac | | Under 2 s |

The lenient score shows whether a model misheard `карточка` or only spelled it `cartocica`.

## Risks

| Risk | Answer |
|---|---|
| Training damages the model | Hour-8 checkpoint |
| Synthetic voices sound wrong in mixed sentences | Listen to 20 clips first; try another voice or [MOSS-TTS](https://huggingface.co/OpenMOSS-Team/MOSS-TTS-v1.5) |
| Too few speakers | Report results per speaker |
| FraPiz recordings are non-commercial | Demo only; leave them out of a "clean" version |
