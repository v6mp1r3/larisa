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

**Effect on routing** (measured 20 December 2026, details in [results.md](results.md)): when Russian words are
typed in Latin letters, the right department goes from 85% to 91% (first router: 74% to 80%). On text that already follows our spelling,
and on 40 real messages, it changes nothing. The list is too small for how people really write.
