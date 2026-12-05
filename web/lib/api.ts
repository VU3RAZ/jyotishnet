// SPDX-License-Identifier: AGPL-3.0-or-later
// Typed client for the JyotishNet API (proxied at /api).

import { engineCall, engineOk } from "./engine/client";
import { getLang } from "./i18n";

/** Endpoints that return engine-written text take the interface language (layer 3). */
const lang = (path: string) => (getLang() === "en" ? path : `${path}?lang=${getLang()}`);

export type Birth = {
  local_datetime: string; // "YYYY-MM-DDTHH:MM:SS", local clock time
  latitude: number;
  longitude: number;
  utc_offset_hours: number;
  /** Rodden rating of the birth time: the window for stability scores (unrated: as C). */
  rating?: Rating;
};
export type Rating = "AA" | "A" | "B" | "C";

export type Point = {
  code: string;
  longitude: number;
  sign: number;
  degree: number;
  nakshatra: string;
  pada: number;
  nakshatra_lord: string;
  house: number;
  vargas: Record<string, number>;
  speed: number | null;
  retrograde: boolean | null;
  dignity: string | null;
  vargottama: boolean | null;
  nadiamsa?: { division: number; index: number; name: string };
};

export type Chart = {
  jd_ut: number;
  ayanamsa: number;
  lagna: Point;
  grahas: Record<string, Point>;
  special?: Record<string, Point>;
  yogi?: { point: number; yogi: string; sahayogi: string; avayogi_point: number; avayogi: string };
  karakas?: Record<string, string>;   // AK, AmK, ... -> graha
  arudhas?: number[];                 // signs of A1 (AL) .. A12 (UL)
  sunrise_utc: string;
  warnings?: string[];
  source?: "browser" | "api";         // which engine computed it (M3.5)
};

export type RunningPeriod = { lord: string; name?: string | null; level: number; start: string; end: string };

export type Boundary = { key: string; offset_min: number; utc: string; before: number; after: number };

async function post<T>(path: string, body: unknown, signal?: AbortSignal, method = "POST"): Promise<T> {
  const r = await fetch(`/api${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok) {
    const detail = await r.text();
    throw new Error(`${path} failed (${r.status}): ${detail.slice(0, 200)}`);
  }
  return r.json() as Promise<T>;
}

/** Browser engine first (M3.5: same results, no network), the API if it cannot run. */
async function local<T>(req: Parameters<typeof engineCall>[0], remote: () => Promise<T>): Promise<T & { source: Source }> {
  if (engineOk()) {
    try {
      return { ...(await engineCall<T>(req)), source: "browser" };
    } catch (e) {
      if (engineOk()) throw e;          // a real error from the engine (e.g. polar latitude)
    }
  }
  return { ...(await remote()), source: "api" };
}
export type Source = "browser" | "api";

export const api = {
  chart: (birth: Birth, vargas: number[], signal?: AbortSignal) =>
    local({ op: "chart", birth, vargas }, () => post<Chart>(lang("/v1/chart"), { birth, vargas }, signal)),
  runningDasha: (birth: Birth, atUtc: string, signal?: AbortSignal) =>
    local({ op: "running", birth, atUtc }, () => post<{ running: RunningPeriod[] }>("/v1/dasha",
      { birth, system: "vimshottari", levels: 3, at: atUtc }, signal)),
  /** Time-zone warnings for a birth record (India before 1956); never changes a chart. */
  birthWarnings: (birth: Birth, signal?: AbortSignal) =>
    post<{ warnings: string[] }>(lang("/v1/birth/warnings"), { birth }, signal),
  boundaries: (birth: Birth, windowMin: number, vargas: number[], signal?: AbortSignal) =>
    local({ op: "boundaries", birth, windowMin, vargas }, () => post<{ changes: Boundary[] }>("/v1/boundaries",
      { birth, window_min: windowMin, step_s: 10, vargas }, signal)),
};

// --- Rectification helpers ---------------------------------------------------

export type RuleSet = "classical" | "modern";
export type ClassicalRule = {
  id: string; polarity: "good" | "adverse";
  significators: { kind: string; houses?: number[]; graha?: string; cite: string }[];
  transit: { kind: string; cite: string } | null; notes: string;
};
export type EventRule = {
  id: string; name: string; d1_houses: number[]; varga: number; varga_houses: number[];
  karaka: string; check_only: boolean; indicative: boolean; classical: ClassicalRule;
};
export type LifeEvent = { type: string; date: string };
export type EventCheck = {
  event: string; name: string; date: string; mahadasha: string | null; antardasha: string | null;
  maha_links: string[]; antar_links: string[]; double_transit_houses: number[];
  score: number; verdict: "strong" | "partial" | "weak"; check_only: boolean;
  rule_set: RuleSet; max_score: number;
  /** Classical rules only: the antardasha's quality and the cited reasons. */
  quality: "good" | "mixed" | "bad" | null; quality_reasons: string[]; transit: string[];
};
export type FitCurve = {
  points: { offset_s: number; score: number }[];
  best: { offset_s: number; score: number } | null;
  helps_decide: boolean[];
  max_score: number;
  /** How often random event dates fit this chart as well as the real ones. */
  significance: {
    shuffles: number; random_at_least: number; p_value: number;
    random_best_median: number; random_best_p95: number;
    verdict: "unlikely by chance" | "weak" | "no signal"; null_dates: [string, string];
  } | null;
};
export type IndicativePeriod = {
  mahadasha: string; antardasha: string; start: string; end: string;
  maha_links: string[]; antar_links: string[]; quality_reasons?: string[];
};

/** Which sign of each varga's Lagna the life events support across the birth window. */
export type VargaOption = {
  sign: number; share: number; spans: [number, number][]; recorded: boolean; score: number;
  events: { event: string; date: string; mahadasha: string | null; antardasha: string | null;
    maha_linked: boolean; antar_linked: boolean; score: number }[];
};
export type VargaFit = {
  window_min: number; points: number; events: number; rules: string; offsets_min: number[];
  vargas: { varga: number; judged: string[]; events: number; max_score: number; options: VargaOption[];
    best: number | null;
    /** Per candidate time (offsets_min): the varga's Lagna sign and the events' total score. */
    signs: number[]; scores: number[];
    significance: { shuffles: number; random_at_least: number; p_value: number;
      verdict: "unlikely by chance" | "weak" | "no signal" } | null }[];
};

export const btr = {
  vargas: (birth: Birth, events: LifeEvent[], windowMin: number) =>
    post<VargaFit>("/v1/btr/vargas", { birth, events, window_min: windowMin }),
  events: () => fetch("/api/v1/btr/events").then((r) => r.json() as Promise<{ events: EventRule[] }>),
  check: (birth: Birth, events: LifeEvent[], ruleSet: RuleSet) =>
    post<{ checks: EventCheck[] }>(lang("/v1/btr/check"), { birth, events, rule_set: ruleSet }),
  curve: (birth: Birth, events: LifeEvent[], windowMin: number, stepS: number, ruleSet: RuleSet) =>
    post<FitCurve>("/v1/btr/curve", { birth, events, window_min: windowMin, step_s: stepS, rule_set: ruleSet }),
  indicative: (birth: Birth, ruleSet: RuleSet) =>
    post<{ periods: Record<string, IndicativePeriod[]> }>(lang("/v1/btr/indicative"), { birth, rule_set: ruleSet }),
};

// --- Analysis views -------------------------------------------------------------

export type Yoga = {
  id: string; name: string; group: string; present: boolean; cancelled: boolean;
  evidence: string[]; summary: string; source: { text: string; section: string }; status: string;
};
export type Ashtakavarga = {
  bav: Record<string, number[]>; sav: number[];
  bav_trikona: Record<string, number[]>; bav_reduced: Record<string, number[]>;
  rasi_pinda: Record<string, number>; graha_pinda: Record<string, number>;
  shodhya_pinda: Record<string, number>;
};
export type PlanetStrength = {
  sthana: Record<string, number>; dig: number; kala: Record<string, number>; cheshta: number;
  naisargika: number; drik: number; total_virupas: number; rupas: number;
  required_rupas: number; ratio: number; cheshta_counted: boolean; ishta: number; kashta: number;
};
export type Shadbala = {
  planets: Record<string, PlanetStrength>;
  wars: { planets: string[]; separation_deg: number }[];
  houses: {
    house: number; sign: number; lord: string; lord_virupas: number; dig: number; drik: number;
    total_virupas: number; rupas: number;
  }[];
  avasthas: Record<string, { baladi: string; jagradadi: string; moods: string[] }>;
};
export type DashaSystem = "vimshottari" | "ashtottari" | "yogini" | "chara" | "narayana"
  | "lagnamsaka" | "padanaathamsa" | "sudasa" | "drig" | "lagna_kendradi" | "ak_kendradi"
  | "trikona" | "chara_parasara" | "chara_rangacharya" | "yogardha" | "shoola" | "niryana_shoola"
  | "brahma" | "sthira" | "mandooka_knrao" | "navamsa" | "varnada";
const GRAHA_DASHAS: DashaSystem[] = ["vimshottari", "ashtottari", "yogini"];
export type DashaPeriod = {
  lord: string; name?: string | null; start: string; end: string; level: number;
  children?: DashaPeriod[];
};

export type TransitPlanet = {
  code: string; longitude: number; sign: number; house_from_moon: number; good: boolean;
  vedha_from: string[]; vedha_to: string[]; tara: string; tara_number: number; murthi: string | null;
  av_score: number | null; sav_score: number | null; kakshya: string | null; kakshya_good: boolean | null;
  bindu_from: string[];
};
export type Transits = {
  planets: Record<string, TransitPlanet>;
  saturn_phase: string | null;
  saturn_spells: { phase: string; start: string; end: string }[];
};

export type PanchangaElement = {
  kind: string; index: number; name: string; lord: string | null; end_utc: string; fraction_left: number;
};
export type Span = [string, string];
export type Panchanga = {
  utc_offset_hours: number;
  birth: {
    samvatsara: string; masa: string; weekday: string; tithi: PanchangaElement;
    nakshatra: PanchangaElement; yoga: PanchangaElement; karana: PanchangaElement;
    hora_lord: string; sunrise_utc: string; sunset_utc: string; janma_ghatis: number;
  };
  day: {
    sunrise_utc: string; sunset_utc: string; next_sunrise_utc: string; weekday: string;
    tithis: PanchangaElement[]; nakshatras: PanchangaElement[]; yogas: PanchangaElement[];
    karanas: PanchangaElement[]; rahu_kala: Span; gulika_kala: Span; yamaganda: Span;
    durmuhurta: Span[]; varjya: Span[]; moonrise_utc: string | null; moonset_utc: string | null;
    moon_sign: number; moon_sign_end_utc: string | null;
  };
};

export type Vimshopaka = {
  planets: Record<string, Record<string, number>>;     // graha -> scheme -> points of 20
  weights: Record<string, Record<string, number>>;     // scheme -> "D9" -> weight
};
export type YogaOptions = { strong_lord: "dignity" | "shadbala"; gajakesari: "bphs" | "phaladeepika" };
export const DEFAULT_YOGA_OPTIONS: YogaOptions = { strong_lord: "dignity", gajakesari: "bphs" };

export const analysis = {
  panchanga: (birth: Birth) => post<Panchanga>("/v1/panchanga", { birth }),
  yogas: (birth: Birth, options: YogaOptions = DEFAULT_YOGA_OPTIONS) =>
    post<{ yogas: Yoga[] }>(lang("/v1/yogas"), { birth, include_absent: true, ...options }),
  vimshopaka: (birth: Birth, saptavarga_weights: "bphs" | "jhora") =>
    post<Vimshopaka>("/v1/vimshopaka", { birth, saptavarga_weights }),
  ashtakavarga: (birth: Birth) => post<Ashtakavarga>("/v1/ashtakavarga", { birth }),
  shadbala: (birth: Birth) => post<Shadbala>("/v1/shadbala", { birth }),
  transits: (birth: Birth, transit: Birth) => post<Transits>("/v1/transits", { birth, transit }),
  dashas: (birth: Birth, system: DashaSystem) =>
    post<{ system: string; periods: DashaPeriod[]; applicable?: boolean }>("/v1/dasha",
      { birth, system, levels: GRAHA_DASHAS.includes(system) ? 3 : 2 }),
};

// Saved charts (M3.1): kept in a SQLite file next to the API, never sent elsewhere.
export type Note = { id: number; text: string; created: string; updated: string };
export type SavedChart = {
  id: number; name: string; birth: Birth; place: string; events: LifeEvent[];
  created: string; updated: string; notes?: Note[]; note_count?: number;
};

async function call<T>(path: string, method = "GET"): Promise<T> {
  const r = await fetch(`/api${path}`, { method });
  if (!r.ok) throw new Error(`${path} failed (${r.status})`);
  return (r.status === 204 ? undefined : r.json()) as Promise<T>;
}

export const library = {
  list: (q = "") => call<{ charts: SavedChart[] }>(`/v1/charts?q=${encodeURIComponent(q)}`),
  get: (id: number) => call<SavedChart>(`/v1/charts/${id}`),
  create: (c: { name: string; birth: Birth; place?: string; events?: LifeEvent[] }) =>
    post<SavedChart>("/v1/charts", c),
  update: (id: number, c: Partial<{ name: string; birth: Birth; place: string; events: LifeEvent[] }>) =>
    post<SavedChart>(`/v1/charts/${id}`, c, undefined, "PUT"),
  remove: (id: number) => call<void>(`/v1/charts/${id}`, "DELETE"),
  addNote: (id: number, text: string) => post<Note>(`/v1/charts/${id}/notes`, { text }),
  updateNote: (noteId: number, text: string) => post<Note>(`/v1/notes/${noteId}`, { text }, undefined, "PUT"),
  removeNote: (noteId: number) => call<void>(`/v1/notes/${noteId}`, "DELETE"),
};

// Rule-based readings (M3.4): ranked factors and a draft whose sentences cite engine facts.
export type ReadingTopic = {
  id: string; name: string; group: string; houses: number[]; karaka: string;
  varga: number | null; technical_only: boolean;
  /** How factors' readings are named for this topic, e.g. "favours the native". */
  theme: string; labels: Record<"supports" | "obstructs" | "mixed", string>;
};
export type ReadingFact = { id: string; kind: string; text: string };
export type ReadingFactor = {
  key: string; role: string; subject: string; varga: number;
  direction: "supports" | "obstructs" | "mixed"; weight: number; score: number;
  reasons: string[]; facts: string[]; uncertain: boolean;
  /** How many of the k charts over the birth window rank this factor too (null: not computed). */
  stability: number | null;
};
export type ReadingSentence = { text: string; cites: string[]; factor: string; uncertain: boolean; stability: number | null };
export type Reading = {
  topic: ReadingTopic & { source: { text: string; section: string }; status: string };
  facts: ReadingFact[]; factors: ReadingFactor[]; sentences: ReadingSentence[];
  dropped: { text: string | null; reason: string }[]; disclaimers: string[]; notes: string[]; note: string;
  /** Current-period scope only: the running mahadasha and antardasha, with how each is tied to the topic. */
  periods: ReadingPeriod[];
  /** Birth-time window (minutes either side) and the number of charts over it. */
  window_min: number; k: number | null;
};
export type ReadingPeriod = {
  level: number; lord: string; start: string; end: string; tied: string[]; factor: string | null;
};

export const readings = {
  topics: () => call<{ topics: ReadingTopic[] }>("/v1/reading/topics"),
  /** `date` (local YYYY-MM-DD) adds the running Vimshottari lords; omit for the natal promise. */
  reading: (birth: Birth, topic: string, date: string | null) =>
    post<Reading>(lang("/v1/reading"), { birth, topic, ...(date ? { date } : {}) }),
  feedback: (f: { topic: string; factor: string; verdict: "accept" | "reject"; chart_id: number | null; birth: Birth }) =>
    post<{ id: number }>("/v1/reading/feedback", f),
};

// Classical verse cards (pilot: BPHS, effects of the house lords) and the LLM write-up.
export type ClassicalResult = {
  say: string; topics: string[]; reads: "favours" | "against" | "mixed";
  handling: "show" | "sensitive" | "check_only"; weight: number; cancelled_by: string | null;
};
export type ClassicalMatch = {
  card: string; refs: Record<string, string>; title: string; book: string;
  /** BPHS 24 cards only: the lord, its house and the house it is in. */
  lord?: string; lord_of?: number; in_house?: number;
  strength: "full" | "middling" | "little" | null; evidence: string[]; results: ClassicalResult[]; notes: string;
  /** The verse from the private corpus on this computer (Santhanam's English, Jha's Sanskrit). */
  verse: { translation: string; notes: string; sanskrit: string; label: string } | null;
};
export type Classical = {
  source: { text: string; section: string; editions: Record<string, number> }; status: string;
  principles: { id: string; say: string }[]; matches: ClassicalMatch[];
  used: { card: string; say: string; weight: number; topics: string[] }[];
  corpus: boolean; technical_topics: string[]; topic_names: Record<string, string>; llm: LlmInfo;
};
/** The model that writes readings (set on the API's computer; the key never comes here). */
export type LlmInfo = { endpoint: string; host: string; model: string | null; local: boolean };
/** The model settings (GET /v1/llm/settings); the key itself never comes to the page. */
export type LlmSettings = {
  editable: boolean; url: string | null; model: string | null; timeout: number | null;
  default_url: string; default_timeout: number;
  key: "none" | "session" | "remembered" | "environment"; can_remember: boolean;
  locked: ("url" | "model" | "key" | "timeout")[]; active: LlmInfo;
};
export type LlmSettingsIn = {
  url: string | null; model: string | null; timeout: number | null;
  key_action: "keep" | "set" | "clear"; key?: string; remember: boolean;
};
export type LlmTest = { ok: boolean; endpoint: string; model: string | null; models: string[]; has_model: boolean | null; error: string | null };
async function settingsCall(method: "PUT" | "DELETE", body?: LlmSettingsIn): Promise<LlmSettings> {
  const r = await fetch("/api/v1/llm/settings", {
    method, headers: { "Content-Type": "application/json", "X-JyotishNet": "1" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let detail = await r.text();
    try { detail = JSON.parse(detail).detail ?? detail; } catch { /* plain text */ }
    throw new Error(typeof detail === "string" ? detail.slice(0, 300) : JSON.stringify(detail).slice(0, 300));
  }
  return r.json() as Promise<LlmSettings>;
}
export const llmSettings = {
  get: async (): Promise<LlmSettings> => {
    const r = await fetch("/api/v1/llm/settings");
    if (!r.ok) throw new Error(`settings failed (${r.status})`);
    return r.json() as Promise<LlmSettings>;
  },
  save: (body: LlmSettingsIn) => settingsCall("PUT", body),
  reset: () => settingsCall("DELETE"),
  test: () => post<LlmTest>("/v1/llm/test", {}),
};

export type ClassicalWriting = {
  text: string; endpoint: string;
  check: { sentences: number; problems: string[]; cited: string[]; coverage: number; uncited: string[] };
  meta: { seconds: number; model?: string; finish?: string };
};
export const classical = {
  cards: (birth: Birth, astrologer: boolean) => post<Classical>("/v1/classical", { birth, astrologer }),
  write: (birth: Birth, topic: string | null, signal?: AbortSignal) =>
    post<ClassicalWriting & { empty: boolean }>("/v1/classical/reading", { birth, ...(topic ? { topic } : {}) }, signal),
};

// Period verse cards (BPHS 47, 52-60: the running Vimshottari Mahadasha and Antardasha) and the LLM write-up.
export type RunningPeriods = {
  md: string; ad: string; md_from: string; md_to: string; ad_from: string; ad_to: string; md_no: number;
  pd?: string; pd_from?: string; pd_to?: string; sd?: string; sd_from?: string; sd_to?: string;
  prd?: string; prd_from?: string; prd_to?: string;
};
/** How deep the period verses go: 2 Antardasha, 3 Pratyantardasha, 4 Sookshma, 5 Prana. */
export type PeriodDepth = 2 | 3 | 4 | 5;
export type PeriodVerses = {
  date: string; periods: RunningPeriods | null; matches: ClassicalMatch[]; status: string;
  used: { card: string; say: string; weight: number; topics: string[] }[];
  corpus: boolean; technical_topics: string[]; topic_names: Record<string, string>; llm?: LlmInfo;
};
export const periodVerses = {
  /** at: the moment (UT, "YYYY-MM-DDTHH:MM") for Sookshma and Prana periods, else noon of `on`. */
  cards: (birth: Birth, on: string, astrologer: boolean, depth: PeriodDepth = 3, at?: string) =>
    post<PeriodVerses>("/v1/classical/periods", { birth, on, astrologer, depth, at }),
  write: (birth: Birth, on: string, depth: PeriodDepth = 3, at?: string, signal?: AbortSignal) =>
    post<ClassicalWriting & { empty: boolean; periods: RunningPeriods | null }>("/v1/classical/periods/reading", { birth, on, depth, at }, signal),
};

// Transit verse cards (Phaladeepika ch. 26) for the transit moment, and the LLM write-up.
export type TransitVerseMatch = {
  card: string; refs: Record<string, string>; planet: string; house: number; sign: number; good: boolean;
  dignity: string; bindus: number | null; retrograde: boolean; entered: string; leaves: string;
  active_now: boolean; active_spans: [string, string][]; acting: "now" | "later" | "past" | "never";
  evidence: string[]; results: (Omit<ClassicalResult, "cancelled_by"> & { cancelled_by: string | null })[]; notes: string;
  verse: { translation: string; notes: string; label: string } | null;
};
export type TransitVerses = {
  source: { text: string; section: string; editions: Record<string, number> }; status: string;
  principles: { id: string; say: string }[]; date: string; matches: TransitVerseMatch[];
  used: { card: string; say: string; weight: number }[];
  corpus: boolean; technical_topics: string[]; topic_names: Record<string, string>; llm?: LlmInfo;
};
export const transitVerses = {
  cards: (birth: Birth, transit: Birth, astrologer: boolean) =>
    post<TransitVerses>("/v1/classical/transits", { birth, transit, astrologer }),
  write: (birth: Birth, transit: Birth, signal?: AbortSignal) =>
    post<ClassicalWriting & { empty: boolean }>("/v1/classical/transits/reading", { birth, transit }, signal),
};
