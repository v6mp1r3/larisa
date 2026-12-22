"""Our own decision model: BGE-M3 whose top 12 of 24 layers, and the decision layer, were trained by us.

It learned from Qwen3.6-27B (an open model, run offline) how likely each department is for every training
message, see router/teach/. Qwen is not needed to run it. Only the layers we trained are in
router/own/model.safetensors (302 MB, in Git LFS); the lower half comes from the cached BGE-M3.
"""
import json
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parent / "own" / "model.safetensors"
BASE = "BAAI/bge-m3"
SHARPNESS = 16  # vectors have length 1, so they are scaled before the decision layer


def problem():
    """Why the model cannot be used, or an empty string."""
    how = "run: git lfs pull, or train it: python -m router.teach.train"
    if not FILE.exists():
        return f"{FILE} is missing, {how}"
    if FILE.stat().st_size < 300_000_000:
        return f"{FILE} is incomplete or a Git LFS pointer, {how}"
    return ""


@lru_cache(maxsize=1)
def _load():
    import torch
    from safetensors import safe_open
    from transformers import AutoModel, AutoTokenizer, logging

    from router.common import cleanup_version

    logging.set_verbosity_error()  # it lists the unused pooling layer as a problem
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    with safe_open(FILE, "pt") as f:
        info = {k: json.loads(v) for k, v in f.metadata().items()}
        ours = {k: f.get_tensor(k).float() for k in f.keys()}
    if info["cleanup"] != cleanup_version():
        raise RuntimeError("The cleanup code changed after training. Train again: see router/teach/README.md")
    model = AutoModel.from_pretrained(BASE, local_files_only=True, dtype=torch.float32, add_pooling_layer=False)
    weight, bias = ours.pop("decision.weight"), ours.pop("decision.bias")
    unknown = model.load_state_dict(ours, strict=False).unexpected_keys
    if unknown:
        raise RuntimeError(f"model.safetensors does not fit {BASE}: {unknown[:3]}")
    return model.to(device).eval(), AutoTokenizer.from_pretrained(BASE, local_files_only=True), weight, bias, info


def info():
    """{"labels", "limit", "temperature", "cleanup", ...} saved with the model."""
    return _load()[4]


def probabilities(texts):
    """One {department: probability} per text. The texts are cleaned here, as in training."""
    import torch

    from router.common import normalize

    model, tokenizer, weight, bias, saved = _load()
    out = []
    with torch.inference_mode():
        for i in range(0, len(texts), 32):
            batch = tokenizer([normalize(t) for t in texts[i:i + 32]], padding=True, truncation=True, max_length=512,
                              return_tensors="pt").to(model.device)
            first = model(**batch).last_hidden_state[:, 0].float().cpu()
            vector = torch.nn.functional.normalize(first, dim=-1) * SHARPNESS
            scores = (vector @ weight.T + bias).double() / saved["temperature"]
            out += [dict(zip(saved["labels"], row)) for row in torch.softmax(scores, -1).tolist()]
    return out
