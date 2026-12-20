"""Tokens per word, Cyrillic vs Latin words, and exact round trip, for three tokenizers.

    pip install tokenizers
    python3 cleanup/measure.py                      # the 136 recording texts
    python3 cleanup/measure.py FILE [--normalize]   # .md recording file, .jsonl with "text", or one text per line

Only tokenizer.json is downloaded (once, to ~/.cache/larisa-tokenizers). No models.
"""
import argparse
import json
import re
import urllib.request
from pathlib import Path

from tokenizers import Tokenizer

from normalize import normalize

RECORDING = Path(__file__).resolve().parent.parent / "docs/recording/moldovan-texts-to-read.md"
CACHE = Path.home() / ".cache/larisa-tokenizers"
TOKENIZERS = {  # name: (Hugging Face repository, revision)
    "BGE-M3": ("BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181"),
    "GLiNER2.5-multi-Decide": ("fastino/GLiNER2.5-multi-Decide", "36e46e4c94b7307e8bd59b23b6dfa36519a23269"),
    "Whisper large-v3-turbo": ("openai/whisper-large-v3-turbo", "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"),
}
# Hyphens split words here (mi-a is two), which gives the 1,713 words of plan 3.
WORD = re.compile(r"\w+")
CYRILLIC = re.compile(r"[а-яё]", re.I)


def load(repository, revision):
    path = CACHE / f"{repository.replace('/', '--')}-{revision[:8]}.json"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{repository}/resolve/{revision}/tokenizer.json"
        temporary = path.with_suffix(".tmp")
        urllib.request.urlretrieve(url, temporary)
        temporary.replace(path)
    tokenizer = Tokenizer.from_file(str(path))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return tokenizer


def read_texts(path):
    content = path.read_text(encoding="utf-8")
    if path.suffix == ".md":  # the recording file: "- **CODE** text" lines and the LONG paragraphs
        short = re.findall(r"^- \*\*[A-Z]+-\d+\*\* (.+)$", content, re.M)
        long = re.findall(r"^\*\*LONG-\d+\*\* \(\w+\)\n(.+)$", content, re.M)
        return short + long
    if path.suffix == ".jsonl":
        return [json.loads(line)["text"] for line in content.splitlines() if line.strip()]
    return [line.strip() for line in content.splitlines() if line.strip()]


def measure(tokenizer, texts):
    total = words = exact = 0
    split = {"Cyrillic": [0, 0], "Latin": [0, 0]}  # [tokens, words]
    for text in texts:
        ids = tokenizer.encode(text, add_special_tokens=False).ids
        total += len(ids)
        exact += tokenizer.decode(ids, skip_special_tokens=False) == text
        for word in WORD.findall(text):
            words += 1
            if word.isdigit():
                continue
            kind = split["Cyrillic" if CYRILLIC.search(word) else "Latin"]
            kind[0] += len(tokenizer.encode(" " + word, add_special_tokens=False).ids)
            kind[1] += 1
    return total, words, split, exact


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", nargs="?", type=Path, default=RECORDING)
    parser.add_argument("--normalize", action="store_true", help="run normalize() on each text first")
    args = parser.parse_args()
    texts = read_texts(args.file)
    if args.normalize:
        texts = [normalize(t) for t in texts]
    if not texts:
        parser.error("no texts in the file")

    rows = []
    for name, source in TOKENIZERS.items():
        total, words, split, exact = measure(load(*source), texts)
        per = {k: f"{t / n:.2f}" if n else "-" for k, (t, n) in split.items()}
        rows.append(f"| {name} | {total / words:.2f} | {per['Cyrillic']} | {per['Latin']} | {exact}/{len(texts)} |")
    print(f"{args.file.name}: {len(texts)} texts, {words} words "
          f"({split['Cyrillic'][1]} Cyrillic, {split['Latin'][1]} Latin)\n")
    print("| Tokenizer | Tokens per word | Per Cyrillic word | Per Latin word | Text restored exactly |")
    print("|---|---|---|---|---|")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
