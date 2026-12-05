# Changelog

## 1.2.1: model settings in the program

- **Model settings in the program.** A **Model** dialog in the window bar (and "Change
  the model" under each write button) chooses the server that writes readings: address
  (with Ollama, LM Studio, OpenAI, Anthropic and OpenRouter suggested), model name, API
  key and wait, with a connection test that lists the server's models. Saved in the
  data folder; on Windows the key can be remembered, encrypted for the Windows user
  (DPAPI); otherwise it lasts until the program closes. The key is never shown again or
  sent to the page, and changing the address clears it. Environment variables still win.
  `GET/PUT/DELETE /v1/llm/settings`, `POST /v1/llm/test`.

## 1.2.0: classical verse readings, four workspaces, rectification by varga

- **Classical verse readings.** The chart is read against verse cards from Brihat
  Parashara Hora Shastra (chapters 12-25, 35-44, 47, 52-63, 79) and Phaladeepika
  (chapters 5-10, 14, 18-21, 26): about 1,860 cards, each a condition from the verse and
  our own short wording of its results, with the verse cited. Results that hold are
  grouped by topic (career, marriage, wealth ...) with what favours the native, what goes
  against and what is mixed; a line shared by several topics links to them ("also in"),
  and ⇄ marks a verse that reads the other way elsewhere. Illness, longevity and death
  are check only (never in a reading); the sex of a child is never shown. Every card is
  a draft awaiting the Jyotish reviewer.
- **Readings of the running periods and transits.** The Timing workspace shows the
  verses for the running Vimshottari periods (Mahadasha, Antardasha and, by choice, the
  Pratyantar, Sookshma and Prana periods) and for each planet's transit from the natal
  Moon (Phaladeepika 26, with vedha, bindus and the part of the sign where it acts).
- **Prose from a language model, checked.** "Write this topic as prose" asks a language
  model to write from the matched results only; the engine checks every sentence (a
  citation of a verse that holds, its weight, nothing forbidden, no yoga named). The
  model is any OpenAI-compatible server: a local one by default, or a hosted one with
  `JYOTISHNET_LLM_URL`, `JYOTISHNET_LLM_MODEL` and `JYOTISHNET_LLM_KEY`; the page says
  which model writes and what is sent to it (never the name or birth details).
- **Four workspaces.** Chart (positions, vargas, yogas, Ashtakavarga, strengths),
  Reading, Timing (one reading date for dashas, period verses and transits, with a
  ribbon) and Rectify birth time, under one strip with the native's name, key facts and
  the reading date.
- **Rectification by varga.** For every varga the Lagna signs across the birth-time
  window are scored by the life events judged from that varga, with a check against
  random event dates; the varga rows sit under the life-event fit curve on one time
  axis with one cursor. "Jump to best fit" only when random dates seldom fit as well.
  `POST /v1/btr/vargas`.
- **Birth-time stability** (`POST /v1/stability`): each conclusion checked on 16 charts
  across the time's accuracy window (Rodden rating, saved with the chart). In the API
  only; the badges were taken out of the workbench.
- The verse texts themselves appear only when the private corpus is on the computer;
  they are not in the installer.

## 1.1.0: desktop program, Hindi and Marathi, classical rectification rules

- **The Pothi look (prototype).** The workbench is restyled after the design direction
  of 28 November: handmade-paper ground and lamp-black ink, turmeric gold for what is
  chosen, sindoor for the Lagna and what goes against the native, tulsi green for what
  favours, double rules as in a manuscript, and the time ribbon as the night sky over
  the birth moment. Type is Tiro Devanagari Hindi for headings, names and reading
  drafts and Mukta for text, both drawn for Latin and Devanagari and bundled (SIL Open
  Font License), so Hindi and Marathi set as well as English and the desktop app needs
  no network. A window bar carries the nakshatra-ring mark and the language choice;
  the native's Lagna, Moon and running mahadasha sit under the name.
- **Two columns, as in the design.** The native on the left (name, key facts, the
  birth form folded under "Change birth details", a graha table with houses); the
  ribbon and the two charts on the right. One column below 1100 px.
- **About box** with the version, the AGPL licence in plain words, the link to the
  source, and the Swiss Ephemeris and font credits. `/health` now reports the version.
- **Desktop program:** the window fits the screen it opens on (maximized where the full
  1360 x 900 does not fit); the nakshatra-ring icon (`packaging/make_icon.py`); a
  Windows installer (`packaging/jyotishnet.iss`, Inno Setup) that installs per user
  without an administrator prompt, adds Start-menu and optional desktop shortcuts, and
  whose uninstaller keeps the saved charts in `%APPDATA%\JyotishNet`. CI builds the
  installer, installs it, checks the program answers and uninstalls it.

- **Engine text in Hindi and Marathi.** Reading drafts, the "Why" reasons, the fact
  list, notes and disclaimers, yoga summaries and evidence, rectification reasons and
  the birth-record warnings now come in the chosen language (API: `?lang=hi|mr` on
  `/v1/reading`, `/v1/yogas`, `/v1/btr/check`, `/v1/btr/indicative`,
  `/v1/birth/warnings`, `/v1/chart`). The engine still writes and checks English: each
  string keeps its template and values (`jyotishnet_engine/i18n.py`), and the Hindi or
  Marathi text is written from the same values, never translated from English. The
  safety filter also runs on the Hindi and Marathi text of every sentence. Houses use
  the Sanskrit ordinals (सप्तम भाव / सप्तम स्थान). Book titles in source citations and
  the verifier's technical details stay English. The 16 Nabhasa yoga names were
  missing from the interface vocabulary and are added. Catalogues:
  `src/jyotishnet_engine/locales/hi.yaml`, `mr.yaml`; `tests/test_engine_i18n.py`
  checks they are complete and match the web vocabulary. Draft wording for review.
- **Hindi and Marathi interface.** A language switch in the header (English,
  हिन्दी, मराठी), remembered in the browser. The interface text and the Jyotish
  vocabulary are translated: tabs, forms, tables, help text, chart labels
  (सू चं मं … in the charts, Devanagari sign names, वक्री for retrograde), planets,
  signs, nakshatras, vargas, panchanga names, avasthas, yoga, topic and event
  names, dates. Text the engine writes (reading drafts, reasons, yoga evidence,
  warnings) is still English, and a note says so. Numbers stay in Western digits.
  The wording is a draft for review. `tests/test_web_i18n.py` checks every
  interface string has a Hindi and a Marathi entry with the same placeholders.
- **Rectification: is the best fit real?** The fit curve now comes with a significance
  test. The same chart is scored on 200 sets of random dates for the same event
  types, and the ribbon says how often random dates fit as well. When they often
  do, it says the life events carry no signal and the best fit says nothing about
  the birth time. On random event dates the test flags 3.3% of charts at p ≤ 0.05;
  on events planted where the rules expect them, 98%. See "Rectification fit
  significance" in `docs/DECISIONS.md`.
- **Rectification: classical rules.** A new rule set, now the default, built from
  Brihat Parashara Hora Shastra and Phaladeepika with every condition citing its
  verse. A period gives an event when its lord meets the cited conditions, for
  example Phaladeepika 10.13 for marriage and 12.25 for children. Each antardasha
  is also judged good, mixed or bad by its lord's place and dignity (BPHS ch. 52-60,
  Phaladeepika 20.14 and 20.29), and Jupiter's transit counts where a text gives
  one. The R1 rules stay available as "modern"; research found they are not stated
  in BPHS (`docs/research/BPHS-dasha-events.md`). The Life events panel has a
  switch between the two, and the event table shows the period's quality with
  its reasons.
- **Readings: "favours the native" or "against the native".** In every topic, each
  factor now reads as favouring the native, against the native, or mixed, in place of
  "supports" and "obstructs", in the table and in the draft sentences ("classical
  texts read ... as favouring the native in matters of the father").
- **Readings: the current-period scope always shows the running periods.** With
  "Periods running on …" selected, the reading lists the Vimshottari mahadasha and
  antardasha on that date and says whether each is tied to the topic and added as a
  ranked factor. Before, a lord not tied to the topic added nothing and the reading
  looked the same as the natal promise, with no explanation. A date outside the
  120-year cycle from birth (the 19th-century presets today) is said so.
- **Readings: litigation, enemies and competition.** Planets in the 6th follow what Phaladeepika ch. 8
  says of each one (Mars, Jupiter, Ketu and others destroy enemies; Saturn, Rahu and
  the Moon go against), malefic aspects on the 6th and the 6th lord in the 6th, 8th or
  12th favour (Harsha yoga, Phaladeepika 6.57, 6.63). Before, the general rule
  counted malefics in the 6th as obstructing and contradicted the Harsha yoga listed
  for the same topic. Foreign travel now counts any planet in or aspecting the 12th
  as supporting travel (BPHS 23.11-12), and the health topic reads the 6th and 8th
  lords in a dusthana as favourable (Harsha and Sarala). Every rule cites its verse
  in the "Why" column; see "Reading house rules" in `docs/DECISIONS.md`.
- **Saved charts keep their life events visibly.** The saved-charts panel lists
  the open chart's life events and shows each chart's event count. The Life events
  panel says whether its events are kept with a saved chart or only in this browser,
  and shows an error when saving them fails (before, a failure was silent). The last
  saved chart opened comes back, with its events, after a reload. Picking a preset
  now detaches the saved chart, so events added for the preset no longer go into
  the saved chart.
- **Rectification: Phaladeepika 10.14 for marriage.** The strongest by Shadbala of
  the lords of the 7th lord's sign and navamsa, Venus and the Moon now gives marriage
  in its dasha, and Jupiter's transit for marriage counts only in that planet's
  mahadasha or antardasha. The event table names the four planets with their
  strength. On planted events the fit significance finds about 89% of charts, against
  92% before (118 random charts).
- **Indicative periods start at age 16** (`min_age_years`, default 16). Before, they
  started at birth, so marriage and career periods showed up in childhood.
- Indicative periods now say how much of adult life such periods cover, and that
  one match is weak evidence.
- The fit curve is computed about twice as fast (each candidate time's chart is
  built once and reused).

## 1.0.0 (R1): astrologer workbench with rule-based readings

The first release: milestones M1 to M3 of the plan. JyotishNet runs privately on
your own computer (`scripts/start.sh`, or `scripts\start.bat` on Windows); both
servers listen on 127.0.0.1 only and saved charts stay in a local SQLite file.
Hosting and accounts (M4) and the neural network (phases 2-5) are not part of R1.
The full list of capabilities, with how each was checked, is in
[docs/RELEASE-R1.md](docs/RELEASE-R1.md).

### What is in it

- **Calculation core (Layer 0)**, verified against Jagannatha Hora 8.0 on 55
  golden charts and against PyJHora on 100,000 random charts per check:
  - positions;
  - all 22 JHora vargas and the D150 nadiamsa;
  - Vimshottari, Ashtottari and Yogini dashas, plus 19 Jaimini rasi dashas;
  - chara karakas and arudhas;
  - Ashtakavarga with both reductions and the pindas;
  - Shadbala with Ishta and Kashta phala, Bhava bala and avasthas;
  - Vimshopaka bala in four schemes;
  - special lagnas, upagrahas and the Yogi;
  - the panchanga;
  - transits: gochara, vedha, tara, murthi, kakshya and Sade Sati.
- **Yogas:** 56 cited rules, with evidence, cancellation and strength settings.
- **Rectification helpers:**
  - a boundary map refined to 1 second;
  - 12 event rules;
  - an event check table;
  - a fit curve over the birth window;
  - indicative periods.
- **Rule-based readings:** 18 topics. For each, a fact sheet from the engine,
  ranked factors, and a short draft in which every sentence cites the engine facts
  it rests on. Each draft passes a verifier and a safety filter. Accept/reject
  labels are kept locally for later training.
- **Workbench:**
  - charts:
    - North and South Indian charts for any varga;
    - a multi-varga canvas with linked highlighting;
  - the time ribbon:
    - rectification and transit modes;
    - runs every frame in the browser, from Swiss Ephemeris compiled to
      WebAssembly, and works with the API stopped;
  - analysis tabs:
    - positions, yogas, readings, Ashtakavarga, strengths, dashas and transits;
    - every tab usable at phone width;
  - saved charts with notes and life events.
- **API:** every calculation over HTTP (FastAPI); see README.md for the endpoints.

### Verification at release

Every check below runs in CI on every push, apart from the 100,000-chart PyJHora
run, which runs on version tags:

- `pytest` (unit, property, API and golden tests);
- PyJHora cross-checks (100,000 charts per check on version tags);
- web type-check and build;
- the browser smoke test, including phone width;
- the browser engine's parity with the API on about 700 charts;
- the offline slider test;
- a byte-for-byte rebuild of `swe.wasm`.

The README's "Verification" section gives the numbers.

### Still draft or open

These need a person, usually the Jyotish reviewer. The code runs on the default
recorded in `docs/DECISIONS.md`:

- **Drafts awaiting the Jyotish reviewer:**
  - the 56 yoga rules (#18);
  - the 18 reading topics and their factor weights (#24);
  - the 12 rectification event rules (#20).

  The app labels all of them as drafts.
- **Open decisions:**
  - house system for the model's frame (#1);
  - which Chara/Narayana dasha to lead with (#3);
  - gender-dependent rules, not implemented, gender never asked (#4);
  - Kendra bala houses (#12);
  - Sun/Moon Cheshta (#15);
  - Mercury in Virgo in Chara dasha (#19);
  - Mercury in the 10th in transit vedha, where JHora differs from the
    published table;
  - Sudasa's "sign 12";
  - the Moon's moolatrikona range.

### Known limits

- Polar births (beyond ±66° latitude) are refused: there is no sunrise to base the
  special lagnas, Tribhaga, vara and hora on.
- Bombay Time and Calcutta Time are not modelled. The birth form warns when a
  date and place fall in them so the offset can be entered by hand.
- Dates after 2016 can drift from JHora by its future Delta T (#22).
- Shadbala keeps two decided differences from JHora: Yuddha bala as BPHS, and
  Cheshta bala from astronomical mean motions.
- The browser engine covers the time ribbon (charts, running periods, boundary
  marks) at the default settings. The other tabs still ask the local API.
- The Windows launcher (`scripts/start.bat`) has not been tested on Windows.
- The workbench never predicts a child's sex. It never gives the timing of death,
  serious illness or accidents: those events are check-only in rectification.
