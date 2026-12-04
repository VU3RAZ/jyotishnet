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

The verses are public domain; the project is for private study, and the
editions below are used from the private corpus only.

- **Primary: Dev Chandra Jha, Chaukhamba (Kashi Sanskrit Series 220), with the
  Sudha Hindi commentary.** archive.org OCR text (Devanagari). Its readings are
  closest to Santhanam's; chapters are numbered one higher for Santhanam 11-64
  and 84-97, the same for 66-83 (`tools/corpus/bphs_chapter_map.yaml`; rows
  marked "check" are uncertain).
  `python tools/corpus/parse_sanskrit_jha.py JHA_djvu.txt --out ~/jyotish-corpus/bphs`
  writes `jha.jsonl` (3,360 verses in 91 chapters; Hindi commentary left out).
  The OCR has letter errors (ल/र/क confusions such as "रग्नेशे" for
  "लग्नेशे"); proofread a verse before it goes on a card.
- `python tools/corpus/join_bphs.py --corpus ~/jyotish-corpus/bphs` writes
  `bphs.jsonl`: each Santhanam record with the Jha reference and Sanskrit,
  marked aligned where both editions end the chapter at the same verse. First
  run: 999 of 1,444 records in aligned chapters, 873 with complete Sanskrit;
  chapter 24 = Jha 25, both 148 verses, verse by verse.
- Other editions downloaded for variant readings (archive.org OCR): Ganesh
  Datt Pathak (another recension: e.g. lords in houses is its chapter 13 and
  reads "सहजे षष्ठे", 3rd or 6th), Tara Chandra Shastri and Kamakhya Prasad
  Sharma, Suresh Chandra Mishra.
- sanskritdocuments.org (all 97 chapters, ITRANS, numbering as Santhanam):
  its terms forbid automated or bulk download, so it is not fetched by tools.
  The user may download its files by hand for study and put them in the corpus.

## Phaladeepika: G. S. Kapoor's translation

- Mantreswara, *Phaladeepika*, English translation, commentary and notes by
  G. S. Kapoor (Ranjan). Under copyright: private study, cited by reference only.
- Input: the text layer of the PDF in `sources/gh-astrology-books`
  (`pdftotext -layout`); no OCR needed.
- `python tools/corpus/parse_phaladeepika_kapoor.py kapoor.txt --out ~/jyotish-corpus/phaladeepika`
  writes `kapoor.jsonl` (one record per verse or group: id such as
  `kapoor:26.22-23`, chapter, label, text, the translator's notes apart, flags).
  First run (4 Dec 2026): 757 records in 28 chapters; chapters 23 and 26
  (Ashtakavarga, transits) checked verse by verse. Kapoor prints verse 26.25 as
  "30" (flagged, kept as printed); numbered table rows are kept inside their verse.
- Used by the transit cards (`rules/classical/phaladeepika_26_gochara.yaml`).
- Used by the chart cards for chapters 8, 9 and 10 as well. In chapter 8 the parser files
  the rest of a verse group under the notes when Kapoor's note comes first (for
  example 8.1-4 continues the Sun in houses 9-12 after the note on the 8th); the cards
  were written from both fields, and only Mantreswara's text was used.

## Other classics (in ~/jyotish-corpus/sources; status by edition)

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

## BPHS dasha chapters (Santhanam 47-60)

The scan merges most of each chapter into the notes of its first records, so the verse
panel finds few of these verses. Santhanam's chapters 53 (Moon Mahadasha) and 59 (Ketu)
are missing from the scan, and the scan's "chapter 53" is printed chapter 54 (Mars). The
period cards for 53 and 59 follow the Jha Sanskrit (Jha 54 and 60) and cite Jha only.
