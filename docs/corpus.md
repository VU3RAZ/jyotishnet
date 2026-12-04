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
