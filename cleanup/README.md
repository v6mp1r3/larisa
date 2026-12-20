# Text cleanup (plan 3)

    from cleanup.normalize import normalize

Tests: `python3 -m unittest discover -s cleanup`

`words.csv` (columns `latin,cyrillic`) holds Latin chat spellings of the Russian words in the
recording texts, plus a few common chat words. The spellings were written with an AI assistant
and a team member has reviewed the list and accepted it.

Safety check: the Latin spellings were compared, with and without diacritics, against the
LibreOffice `ro_RO` dictionary and a 50,000-word Romanian frequency list
(hermitdave/FrequencyWords, from subtitles). Colliding words were left out, for example `etaj`,
`raza`, `viza`, `voda`, `tipa`, `balans`, `jaloba`, `svet`, `tri`, `den`. The plan suggests a
`servicii.gov.md` text; that comparison has **not** been done.

Not measured yet: whether cleanup changes routing.
