"""Loads the candidate speech models. Everything runs offline from the local cache."""
import os
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")

import torch
from transformers.utils import logging

logging.set_verbosity_error()
RATE = 16000
MODELS = {
    "whisper": "openai/whisper-large-v3-turbo",
    "frapiz": "FraPiz/whisper-large-v3-turbo-moldovan-romanian",
    "parakeet": "nvidia/parakeet-tdt-0.6b-v3",
    "mixed": "openai/whisper-large-v3-turbo",  # plus our trained layers from speech/train_whisper.py
}
ADAPTER = Path(__file__).resolve().parent.parent / "out" / "whisper-mixed"


def add_trained_layers(model):
    """Original Whisper + our small trained layers, merged into one normal model."""
    from peft import PeftModel

    model = PeftModel.from_pretrained(model, ADAPTER)
    strength = float((ADAPTER / "strength.txt").read_text())
    for module in model.modules():
        if hasattr(module, "lora_A") and getattr(module, "scaling", None):
            module.scaling = {k: strength for k in module.scaling}
    return model.merge_and_unload()


class Speech:
    def __init__(self, name):
        from transformers import AutoProcessor, ParakeetForTDT, WhisperForConditionalGeneration

        self.name, repo = name, MODELS[name]
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.whisper = name != "parakeet"
        cls = WhisperForConditionalGeneration if self.whisper else ParakeetForTDT
        self.dtype = torch.float16 if self.whisper and self.device == "mps" else torch.float32
        self.processor = AutoProcessor.from_pretrained(repo)
        if name == "mixed":  # merge in full precision, then shrink
            model = add_trained_layers(cls.from_pretrained(repo, dtype=torch.float32)).to(self.dtype)
        else:
            model = cls.from_pretrained(repo, dtype=self.dtype)
        self.model = model.to(self.device).eval()

    @torch.inference_mode()
    def transcribe(self, waves, language="ro", hint=None):
        """waves: list of 16 kHz mono float arrays, each under 30 s. Returns (texts, seconds)."""
        start = time.time()
        if self.whisper:
            x = self.processor(waves, sampling_rate=RATE, return_tensors="pt", return_attention_mask=True)
            extra = {"prompt_ids": self.processor.get_prompt_ids(hint, return_tensors="pt").to(self.device)} if hint else {}
            longest = max(len(w) for w in waves) / RATE
            ids = self.model.generate(
                x.input_features.to(self.device, self.dtype),
                attention_mask=x.attention_mask.to(self.device),
                language=language, task="transcribe", num_beams=1, do_sample=False,
                max_new_tokens=min(300, int(20 + 12 * longest)), **extra,  # a limit stops endless repetition
            )
        else:  # Parakeet detects the language itself
            x = self.processor(waves, sampling_rate=RATE, return_tensors="pt").to(self.device)
            out = self.model.generate(**x)
            ids = getattr(out, "sequences", out)
        texts = self.processor.batch_decode(ids, skip_special_tokens=True)
        return [t.strip() for t in texts], time.time() - start
