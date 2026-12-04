# Classical text corpus (for the interpretation engine)

The interpretation engine (proposed: verse cards whose conditions the engine
evaluates, a local LLM that writes readings citing them) needs the classical
texts split into one record per verse. This page lists the sources and where
the corpus lives.

## Where it lives

Outside this repository, in a private folder (default `~/jyotish-corpus/`).
Copyrighted translations are never committed, packaged in the installer or
served by the app. The repository holds only the parsing code
(`tools/corpus/`), and later the verse cards: Sanskrit (public domain), our own
English meaning, references by edition, chapter and verse.

## BPHS: Santhanam's translation (first source)

- R. Santhanam, *Brihat Parasara Hora Sastra*, 2 vols, Ranjan Publications
  (1984). Under copyright: used for private study, cited by reference only.
- Input: the archive.org DjVu OCR text of both volumes. The English OCR is
  good; the Sanskrit is unreadable (the Devanagari was not recognised).
- `python tools/corpus/parse_santhanam.py VOL1.txt VOL2.txt --out ~/jyotish-corpus/bphs`
  writes `santhanam.jsonl` (one record per verse or verse group: id such as
  `santhanam:24.13`, chapter, label as printed ("8-12½"), heading, the verse
  text, the translator's notes kept apart, flags, source line) and
  `santhanam_report.txt` (verses per chapter, gaps).
- First run (4 Dec 2026): 1,444 records in 90 of the 97 chapters; 87% of verse
  numbers up to the last verse found in each chapter. Chapter 24 (lords in
  houses, the pilot): 141 records for verses 1-148, 5 verses missing.
  Missing verses and chapters (54, 59, 75, 83, 89, 91, 94; most others in the
  dasha chapters 46-65) are OCR losses; fix by hand from the scan where needed.
- Santhanam's "Notes" are his commentary, not Parasara: never cite them as BPHS.

## Sanskrit text

The verses are public domain; we need a clean digital edition.

- sanskritdocuments.org has all 97 chapters (ITRANS, transliterated by Ahto
  Jarve), with the same chapter-24 numbering as Santhanam. Its terms forbid
  bulk download and use in apps or AI models without written permission, so it
  is not used unless the user obtains that permission.
- Alternatives: archive.org scans of printed Sanskrit editions (would need
  Devanagari OCR and proofreading).

## Other classics (downloaded for private study; status by edition)

| Text | Edition | Status |
|---|---|---|
| Brihat Jataka | N. Chidambaram Iyer (1885) | Public domain; scan without text layer (needs OCR) |
| Jataka Chandrika | B. Suryanarain Rao (1900) | Public domain; scan without text layer |
| Jataka Parijata | V. Subrahmanya Sastri (2nd ed.) | Check: revised edition |
| Phaladeepika | G. S. Kapoor | Under copyright |
| Saravali | translator to be identified | Likely under copyright |
| Uttara Kalamrita | Ranjan edition | Under copyright |
| Jaimini Sutras | Suryanarain Rao, revised by B. V. Raman | Revision under copyright |
| Sarvartha Chintamani | J. N. Bhasin | Under copyright |
