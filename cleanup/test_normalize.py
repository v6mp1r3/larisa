"""python3 -m unittest discover -s cleanup"""
import csv
import re
import unittest
from pathlib import Path

from normalize import normalize

ROOT = Path(__file__).resolve().parent.parent
RECORDING = ROOT / "docs/recording/moldovan-texts-to-read.md"


class NormalizeTest(unittest.TestCase):
    def test_plan_examples(self):
        self.assertEqual(normalize("Mi s-a blocat kartocika"), "Mi s-a blocat карточка")
        self.assertEqual(normalize("Vreau să închid contul."), "Vreau să închid contul.")
        text = "  Korocea,   am uitat pin-kod şi   parolă. "
        self.assertEqual(normalize(normalize(text)), normalize(text))

    def test_diacritics_and_spaces(self):
        self.assertEqual(normalize("  şi   ţară\n ŞI "), "și țară ȘI")
        self.assertEqual(normalize("s\u0327i t\u0326ara"), "și țara")

    def test_case_and_punctuation(self):
        self.assertEqual(normalize("Kartocika! SROCINO, koroche?"), "Карточка! СРОЧНО, короче?")

    def test_whole_words_only(self):
        for text in ["kartocika2", "superkartocika", "kartocika_x", "pogasesc", "otmenesc", "magaz"]:
            self.assertEqual(normalize(text), text)

    def test_romanian_words_stay(self):
        text = ("da nu ne la de a o am cum mai dom tot net credit procent magazin banca carta cod "
                "parola limita etaj raza tipa viza voda pro iz balans paroli jaloba svet tri den")
        self.assertEqual(normalize(text), text)

    def test_recording_texts_unchanged(self):
        """Those texts already follow the spelling rules, so cleanup must not touch them."""
        lines = [l for l in RECORDING.read_text(encoding="utf-8").splitlines() if re.search("[а-яё]", l)]
        self.assertGreater(len(lines), 100)
        for line in lines:
            self.assertEqual(normalize(line), " ".join(line.split()))

    def test_word_list(self):
        with open(ROOT / "cleanup/words.csv", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        latin = [r["latin"] for r in rows]
        self.assertEqual(len(latin), len(set(latin)), "a Latin spelling appears twice")
        for r in rows:
            self.assertRegex(r["latin"], r"^[a-zăâîșț-]+$")
            self.assertRegex(r["cyrillic"], r"^[а-яё-]+$")


if __name__ == "__main__":
    unittest.main()
