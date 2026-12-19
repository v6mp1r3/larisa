"""Two trained Whisper models that choose every word piece together.

A started as the original Whisper (knows Russian), B as FraPiz (knows Moldovan Romanian). Both were
trained on our mixed speech by speech/train_more.py. They share one vocabulary, so at every step
their opinions are averaged and the best next piece is written.
"""
import time
from pathlib import Path

import torch

from speech.models import MODELS, RATE

FOLDER = Path(__file__).resolve().parent / "joint"  # joint/A and joint/B: small trained layers
BASES = {"A": "whisper", "B": "frapiz"}


def available():
    return all((FOLDER / n / "adapter_model.safetensors").exists() for n in BASES)


class JointSpeech:
    def __init__(self, folder=FOLDER):
        from peft import PeftModel
        from transformers import WhisperForConditionalGeneration, WhisperProcessor

        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.dtype = torch.float16 if self.device == "mps" else torch.float32
        self.processor = WhisperProcessor.from_pretrained(MODELS["whisper"])
        self.models = {}
        for name, base in BASES.items():  # merge in full precision, then shrink
            model = WhisperForConditionalGeneration.from_pretrained(MODELS[base], dtype=torch.float32)
            model = PeftModel.from_pretrained(model, Path(folder) / name).merge_and_unload()
            self.models[name] = model.to(self.device, self.dtype).eval()

    @torch.inference_mode()
    def transcribe(self, waves, only=None):
        """waves: 16 kHz mono arrays under 30 s. only="A" or "B": that model alone. Returns (texts, seconds)."""
        from transformers import LogitsProcessorList
        from transformers.modeling_outputs import BaseModelOutput

        start = time.time()
        x = self.processor(waves, sampling_rate=RATE, return_tensors="pt").input_features.to(self.device, self.dtype)
        names = [only] if only else list(BASES)
        heard = {n: self.models[n].model.encoder(x).last_hidden_state for n in names}
        extra = {}
        if not only:
            state = {}

            def together(ids, scores):
                # the partner keeps its own memory, so it only reads the newest piece
                new = ids if "past" not in state else ids[:, -1:]
                out = self.models["B"](encoder_outputs=(heard["B"],), decoder_input_ids=new,
                                       past_key_values=state.get("past"), use_cache=True)
                state["past"] = out.past_key_values
                other = torch.log_softmax(out.logits[:, -1].float(), -1)
                return 0.5 * torch.log_softmax(scores.float(), -1) + 0.5 * other

            extra["logits_processor"] = LogitsProcessorList([together])
        longest = max(len(w) for w in waves) / RATE
        ids = self.models[names[0]].generate(
            encoder_outputs=BaseModelOutput(last_hidden_state=heard[names[0]]), language="ro", task="transcribe",
            num_beams=1, do_sample=False, max_new_tokens=min(300, int(20 + 12 * longest)), **extra)
        return [t.strip() for t in self.processor.batch_decode(ids, skip_special_tokens=True)], time.time() - start
