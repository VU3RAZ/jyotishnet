# JyotishNet workbench (web)

Next.js + React + TypeScript front end for the JyotishNet API.

## What it does

- **Layout**: the native in a strip at the top (name, birth data, Lagna, Moon and the
  periods running on the reading date; "Reading for" sets that date, with Today; one
  "Astrologer's view" switch; change the birth details; saved charts and notes), and
  four workspaces below, the last one opened kept in this browser:
  **Chart**, **Reading**, **Timing** and **Rectify birth time**. North and South
  Indian charts (SVG) for the Rasi and any divisional chart.
- **Chart**: the Rasi and a chosen varga, with tabs for Positions (special lagnas,
  upagrahas, chara karakas, arudhas, panchanga), Vargas (several divisional charts
  side by side: Shadvarga to Shodashavarga or any choice; hover or click a planet to
  light it up in every chart, with its sign in each varga), Yogas (grouped, with the
  evidence and source; settings for the strong Lagna lord and Gajakesari), Ashtakavarga
  (by reduction stage, with pindas) and Strengths (Shadbala, Bhava bala, avasthas,
  Vimshopaka bala with BPHS or JHora weights).
- **Reading**, classical texts by topic (default): the verse cards of BPHS and
  Phaladeepika whose conditions hold, as topics down the side (each with its count
  and a bar of how many results favour or go against the native) and, for the chosen
  topic, one line per result under Favours, Against and Mixed. Results with the same
  wording share a line with all their verses; ½ and ¼ mark a lord at reduced
  strength (BPHS 24.145-148). A line counted for other topics says so ("also in", each a link to that topic with the line lit up), and a verse that reads the other way elsewhere is marked ⇄ with its other result. A citation opens the verse cards behind the lines (the
  evidence, the strength, and the verse itself when the private corpus is on this
  computer: `JYOTISHNET_CORPUS`, default `~/jyotish-corpus`). The astrologer's view
  adds the results kept out of readings (sensitive, check only); the sex of a child
  is never shown. "Write this topic as prose" asks a language model (see **The
  model** below) to write from that topic's results only; the engine checks every
  sentence (a citation of a verse that holds, its weight, no yoga named, no
  forbidden content). Takes about a minute with the local model.
- **Reading**, ranked factors: pick one of 18 topics and see the factors the
  classical rules weigh for it, ranked, with a short draft in which every sentence
  cites the engine facts it rests on. Scope: the natal promise, or also the
  Vimshottari lords running on the reading date. Accept or reject each factor; the
  choices are kept in the local chart store as future training labels.
- **Timing**: a night-sky slider moves the reading date (±3 days, ±1 year, ±12 years;
  marks where a sub-period begins). Below it the Vimshottari periods running on that
  date and the transits over the birth chart; then two tabs: Dashas (a lifetime
  timeline for Vimshottari, Ashtottari, Yogini and the Jaimini rasi dashas, with
  antardashas and pratyantars, and the verses for the running periods: BPHS 47 and
  52-63 and Phaladeepika 19-21, down to the Pratyantardasha by default or to the
  Sookshma and Prana periods at the ribbon's moment) and Transits (Phaladeepika ch. 26 for each
  planet's transit from the natal Moon, with vedha, aspects, dignity, combustion,
  bindus and when in the sign it acts; and the gochara table). Each has its own
  checked "write" button for the model.
- **Rectify birth time**: a time ribbon moves the birth time within ±30 minutes by
  default (±20 minutes or ±2 hours); marks show where the Lagna and the chosen
  varga's Lagna change sign, and planets that change sign flash. A moved time is a
  trial birth time used by every workspace (shown in the top strip, with a way back
  to the recorded time). **Life events**: enter dated events; each is scored for the
  trial time under a switchable rule set: classical (default; the dasha lords that
  give the event by verses of BPHS and Phaladeepika, the antardasha's quality,
  Jupiter's transit) or modern (the R1 links and double transit). The ribbon draws
  the total fit with "Jump to best fit" and how often random event dates fit as
  well; rows under it judge each varga's Lagna against the events; a panel lists
  indicative periods (from age 16) for marriage, children, career and relocation.
- The eight Jagannatha Hora reference charts are available as presets.
- **Phone width**: every workspace and tab fits a 420 px screen; wide tables scroll
  inside their own box (the smoke test checks each one).
- **The model** that writes the prose is chosen in the **Model** dialog (window bar,
  or "Change the model" under each write button): server address, model name, API key,
  how long to wait, and a connection test that lists the server's models. The dialog
  saves to `llm.json` in the data folder (`%APPDATA%\JyotishNet` on Windows,
  `~/.local/share/jyotishnet` elsewhere; `JYOTISHNET_LLM_SETTINGS` names the file, and
  without it the dialog only shows the settings). The key is sent once and never shown
  again; on Windows, "Remember" keeps it encrypted for the Windows user (DPAPI, in
  `llm.key`), otherwise it lasts until the program closes. Changing the address clears
  the key, so a key never goes to a server it was not given for. Environment variables
  of the API process win over the dialog and lock its fields; any server with the
  OpenAI chat-completions API works:

  | Variable | Meaning | Default |
  |---|---|---|
  | `JYOTISHNET_LLM_URL` | the API base URL | `http://localhost:18889/v1` (Qwen on the GB10 through the tunnel) |
  | `JYOTISHNET_LLM_MODEL` | the model name (hosted services require it) | none |
  | `JYOTISHNET_LLM_KEY` | the API key, sent as a bearer token | none |
  | `JYOTISHNET_LLM_TIMEOUT` | seconds to wait | 600 |

  For example `JYOTISHNET_LLM_URL=https://api.openai.com/v1`, or Anthropic's
  `https://api.anthropic.com/v1/`, or a local Ollama at `http://localhost:11434/v1`,
  with the model name and key. The key stays in the API process: it is never logged,
  written in plain text or sent back to the browser. A server that refuses `max_tokens` or `temperature`
  (OpenAI's reasoning models) is asked again with `max_completion_tokens`. Under each
  write button the page says which model writes; for one outside this computer and
  your own network it says what is sent there: the results (our short wording), their
  verse numbers, the chart facts behind them (lords and houses, conditions; no yoga
  names) and, for period and transit readings, their dates; never the name, the birth
  date, time or place, or the books' text.
- **Saved charts and notes**: save the chart on screen, find saved charts by name,
  reopen them, keep dated notes and the life events with each one (listed in the
  panel, with a count per chart), delete them. The last saved chart opened comes
  back after a reload; picking a preset detaches it.
  They are stored by the API in a SQLite file on this computer
  (`JYOTISHNET_DB`, default `~/.local/share/jyotishnet/jyotishnet.db`). Life events of
  a chart that is not saved stay in this browser, as before.

- **Languages**: English, हिन्दी or मराठी from the switch in the header (kept in this
  browser). The interface and the Jyotish vocabulary are translated (charts use
  सू चं मं … and Devanagari sign names); text the engine writes (reading drafts,
  reasons, yoga evidence, warnings) comes from the API in the same language
  (`?lang=`, catalogues in `src/jyotishnet_engine/locales/`). Strings are wrapped in `t("…")` with the
  English as the key (`lib/i18n.ts`); add the Hindi and Marathi entries to
  `lib/messages/hi.ts` and `mr.ts` (`tests/test_web_i18n.py` fails on a missing one).
  Names the engine sends (nakshatras, panchanga, avasthas, ...) are in `lib/vocab.ts`.

## Run it

```bash
# 1. API (from the repository root)
pip install -e .
uvicorn jyotishnet_api.main:app --port 8000

# 2. Web app (in web/)
npm ci
npm run dev        # http://localhost:3000
```

**Browser engine.** The slider's calculations (charts with all vargas, special
lagnas, upagrahas and Jaimini points; the running Vimshottari periods; the ribbon's
boundary marks) run in the browser: Swiss Ephemeris compiled to WebAssembly
(`public/engine/swe.wasm`, built by `tools/build_swe_wasm.sh` from the same C sources
the API uses) with a TypeScript port of the chart code (`lib/engine/`) in a Web Worker.
A chart takes about 0.5 ms, so the slider updates every frame and works with the API
stopped. The header says "computed in this browser"; if the worker cannot start, the
app falls back to the API. `e2e/engine_parity.py` checks the results equal the API's
(about 700 charts, every field), and `e2e/offline.py` drives the slider with no API.
Everything else (yogas, strengths, readings, saved charts...) still comes from the API.

The app calls `/api/*`, which Next forwards to `JYOTISHNET_API_URL`
(default `http://127.0.0.1:8000`). For a separate deployment, the API also
accepts browser calls from the origins in `JYOTISHNET_CORS`.

## Next steps

1. A TypeScript client generated from the API's OpenAPI spec.
