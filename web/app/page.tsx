// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { BirthForm } from "@/components/BirthForm";
import { ChartCard } from "@/components/ChartCard";
import { DashaPanel } from "@/components/DashaPanel";
import { PlanetTable } from "@/components/PlanetTable";
import { GocharaView } from "@/components/GocharaView";
import { SpecialPoints } from "@/components/SpecialPoints";
import { JaiminiPoints } from "@/components/JaiminiPoints";
import { PanchangaPanel } from "@/components/PanchangaPanel";
import { LibraryPanel } from "@/components/LibraryPanel";
import { DEFAULT_CANVAS, VargaCanvas } from "@/components/VargaCanvas";
import { DEFAULT_RECTIFY_RANGE, RECTIFY_RANGES, RibbonRange, TimeRibbon, TRANSIT_RANGES } from "@/components/TimeRibbon";
import { analysis, api, Birth, btr, Chart, DashaSystem, DEFAULT_YOGA_OPTIONS, EventRule, library, LifeEvent, RuleSet, readings, ReadingTopic, classical, transitVerses, periodVerses,
  SavedChart, Stability, YogaOptions } from "@/lib/api";
import { StabilityBadge } from "@/components/StabilityBadge";
import { VargaEvidence, VargaLanes } from "@/components/VargaEvidence";
import { VimshopakaView } from "@/components/VimshopakaView";
import { EventPanel } from "@/components/EventPanel";
import { AnalysisTabs, TabId } from "@/components/AnalysisTabs";
import { YogaView } from "@/components/YogaView";
import { ReadingScope, ReadingView, Verdict } from "@/components/ReadingView";
import { ClassicalView } from "@/components/ClassicalView";
import { TransitVersesView } from "@/components/TransitVersesView";
import { PeriodVersesView } from "@/components/PeriodVersesView";
import { AshtakavargaView } from "@/components/AshtakavargaView";
import { ShadbalaView } from "@/components/ShadbalaView";
import { DashaTimeline } from "@/components/DashaTimeline";
import { IndicativePanel } from "@/components/IndicativePanel";
import { GrahaList } from "@/components/GrahaList";
import { AboutBox } from "@/components/AboutBox";
import { dms, GRAHA_ORDER, placements } from "@/lib/jyotish";
import { PRESETS } from "@/lib/presets";
import { formatLocal, parseLocal, prettyDate, prettyLocal, toUtcIso } from "@/lib/time";
import { useLive } from "@/lib/useLive";
import { isLang, Lang, LANG_KEY, LANGS, setLang, t } from "@/lib/i18n";
import { eventName, grahaName, signName, term } from "@/lib/vocab";
import type { ChartStyle } from "@/components/ChartFigure";

type Mode = "rectify" | "transit";

const signOf = (v: string) => signName(Number(v));

/** One line on how much of the chart holds across the birth-time window. */
function StabilityLine({ stab }: { stab: Stability }) {
  const u = stab.unstable;
  return (
    <p className="muted small stab-line" title={t("Each conclusion is checked on 16 charts spread across this window. Where they do not all agree it is marked with how many do, e.g. 9/16: then it holds over about that share of the window.")}>
      {u.lagna + u.grahas + u.yogas === 0
        ? t("Birth time ±{w} min: every Lagna, placement and yoga holds across the window.", { w: stab.window_min })
        : t("Birth time ±{w} min: {l} of the 16 varga Lagnas, {g} graha placements in the vargas and {y} yogas change within the window (marked n/16).",
          { w: stab.window_min, l: u.lagna, g: u.grahas, y: u.yogas })}
    </p>
  );
}

function degreesOf(c: Chart): Record<string, number> {
  return Object.fromEntries(GRAHA_ORDER.filter((k) => c.grahas[k]).map((k) => [k, c.grahas[k].degree]));
}

const LAST_CHART_KEY = "jyotishnet.lastChart";

export default function Workbench() {
  // The interface language: set before anything below renders (see lib/i18n.ts).
  const [lang, setLangState] = useState<Lang>("en");
  setLang(lang);
  useEffect(() => {
    try { const s = localStorage.getItem(LANG_KEY); if (isLang(s)) setLangState(s); } catch { /* storage unavailable */ }
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    try { localStorage.setItem(LANG_KEY, lang); } catch { /* storage unavailable */ }
  }, [lang]);
  const [name, setName] = useState(PRESETS[0].name);
  const [birth, setBirth] = useState<Birth>(PRESETS[0].birth);
  const [mode, setMode] = useState<Mode>("rectify");
  const [offset, setOffset] = useState(0);
  const [range, setRange] = useState<RibbonRange>(DEFAULT_RECTIFY_RANGE);
  const [varga, setVarga] = useState(9);
  const [style, setStyle] = useState<ChartStyle>("north");
  const [transitBase, setTransitBase] = useState(() => Date.now());
  const [eventDate, setEventDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [rules, setRules] = useState<EventRule[]>([]);
  const [tab, setTab] = useState<TabId>("positions");
  const [dashaSystem, setDashaSystem] = useState<DashaSystem>("vimshottari");
  const [events, setEvents] = useState<LifeEvent[]>([]);
  const [ruleSet, setRuleSet] = useState<RuleSet>("classical");
  const [savedId, setSavedId] = useState<number | null>(null);
  const [canvasVargas, setCanvasVargas] = useState<number[]>(DEFAULT_CANVAS);
  const [yogaOptions, setYogaOptions] = useState<YogaOptions>(DEFAULT_YOGA_OPTIONS);
  const [vimWeights, setVimWeights] = useState<"bphs" | "jhora">("bphs");
  const [readingTopics, setReadingTopics] = useState<ReadingTopic[]>([]);
  const [readingTopic, setReadingTopic] = useState("career");
  const [readingScope, setReadingScope] = useState<ReadingScope>("period");
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>({});
  const [readingKind, setReadingKind] = useState<"rules" | "verses">("rules");
  const [astrologerView, setAstrologerView] = useState(false);

  useEffect(() => { btr.events().then((r) => setRules(r.events)).catch(() => {}); }, []);
  useEffect(() => { readings.topics().then((r) => setReadingTopics(r.topics)).catch(() => {}); }, []);
  // Events belong to one person: kept with the saved chart, or per chart in this
  // browser for a chart that is not saved.
  const storeKey = `jyotishnet.events.${name}.${birth.local_datetime}`;
  useEffect(() => {
    if (savedId !== null) return;
    try { setEvents(JSON.parse(localStorage.getItem(storeKey) ?? "[]")); } catch { setEvents([]); }
  }, [storeKey, savedId]);
  const [savedName, setSavedName] = useState<string | null>(null);
  const [eventSaveError, setEventSaveError] = useState("");
  function remember(c: SavedChart | null) {
    setSavedId(c?.id ?? null); setSavedName(c?.name ?? null);
    try {
      if (c) localStorage.setItem(LAST_CHART_KEY, String(c.id)); else localStorage.removeItem(LAST_CHART_KEY);
    } catch { /* storage unavailable */ }
  }
  function openSaved(c: SavedChart) {
    remember(c); setName(c.name); setBirth(c.birth); setEvents(c.events); setOffset(0); setEventSaveError("");
  }
  // Reopen the saved chart that was open last, with its life events.
  useEffect(() => {
    let id: number | null = null;
    try { id = Number(localStorage.getItem(LAST_CHART_KEY)) || null; } catch { /* storage unavailable */ }
    if (id === null) return;
    library.get(id).then(openSaved).catch(() => remember(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  function saveEvents(next: LifeEvent[]) {
    const sorted = [...next].sort((a, b) => a.date.localeCompare(b.date));
    setEvents(sorted);
    if (savedId !== null) {
      setEventSaveError("");
      library.update(savedId, { events: sorted }).catch((e) =>
        setEventSaveError(t("The events could not be saved with the chart: {why}", { why: e instanceof Error ? e.message : String(e) })));
      return;
    }
    try { localStorage.setItem(storeKey, JSON.stringify(sorted)); } catch { /* storage unavailable */ }
  }

  const baseMs = mode === "rectify"
    ? parseLocal(birth.local_datetime)
    : transitBase + birth.utc_offset_hours * 3600_000;
  const momentMs = baseMs + offset * 1000;
  const moving: Birth = { ...birth, local_datetime: formatLocal(momentMs) };

  const live = useLive(JSON.stringify([moving, varga]), () => api.chart(moving, [1, varga]));
  const chart_ = live.data;
  const natal = useLive(mode === "transit" ? JSON.stringify([birth, varga]) : null,
    () => api.chart(birth, [1, varga]));
  const dashaAt = mode === "rectify" ? `${eventDate}T12:00:00` : toUtcIso(momentMs, birth.utc_offset_hours);
  const dasha = useLive(JSON.stringify([mode === "rectify" ? moving : birth, dashaAt.slice(0, 13)]),
    () => api.runningDasha(mode === "rectify" ? moving : birth, dashaAt), 250);
  const bounds = useLive(mode === "rectify" ? JSON.stringify([birth, varga]) : null,
    () => api.boundaries(birth, 120, [1, varga]));

  const rectify = mode === "rectify";
  const evKey = JSON.stringify(events);
  const checks = useLive(rectify && events.length ? JSON.stringify([moving, evKey, ruleSet, lang]) : null,
    () => btr.check(moving, events, ruleSet), 120);
  const windowMin = Math.min(range.seconds / 60, 120);
  const curve = useLive(rectify && events.length ? JSON.stringify([birth, evKey, windowMin, ruleSet]) : null,
    () => btr.curve(birth, events, windowMin, windowMin <= 30 ? 30 : 60, ruleSet), 300);
  // Which sign of each varga's Lagna the events support, across the ribbon's window
  // (drawn as rows under the ribbon's fit curve, on the same time scale).
  const vargaFit = useLive(rectify && events.length ? JSON.stringify([birth, evKey, windowMin]) : null,
    () => btr.vargas(birth, events, windowMin), 300);
  const eventNames = Object.fromEntries(rules.map((r) => [r.id, eventName(r.id, r.name)]));
  const fitSig = curve.data?.significance ?? null;
  const indicative = useLive(rectify ? JSON.stringify([moving, ruleSet, lang]) : null,
    () => btr.indicative(moving, ruleSet), 250);

  // Analysis views follow the chart on the ribbon in rectify mode, the birth chart in transit mode.
  const subject = rectify ? moving : birth;
  const subjectKey = JSON.stringify(subject);
  // Birth-time stability (M6): the subject chart at 16 times across its rating's window.
  // Badges show only for the chart they were computed for (not while the ribbon moves on).
  const stabKey = JSON.stringify([subject, yogaOptions]);
  const stabLive = useLive(stabKey, () => analysis.stability(subject, yogaOptions)
    .then((r) => ({ ...r, key: stabKey })), 250);
  const stab: Stability | null = stabLive.data?.key === stabKey ? stabLive.data : null;
  const yogas = useLive(tab === "yogas" ? JSON.stringify([subject, yogaOptions, lang]) : null,
    () => analysis.yogas(subject, yogaOptions), 200);
  const av = useLive(tab === "ashtakavarga" ? subjectKey : null, () => analysis.ashtakavarga(subject), 200);
  const sb = useLive(tab === "shadbala" ? subjectKey : null, () => analysis.shadbala(subject), 200);
  const vim = useLive(tab === "shadbala" ? JSON.stringify([subject, vimWeights]) : null,
    () => analysis.vimshopaka(subject, vimWeights), 200);
  // The canvas follows the ribbon in rectify mode and shows the birth chart in transit mode.
  const canvas = useLive(tab === "vargas" ? JSON.stringify([subject, canvasVargas]) : null,
    () => api.chart(subject, canvasVargas));
  const panchanga = useLive(tab === "positions" ? subjectKey : null, () => analysis.panchanga(subject), 250);
  const transitAt: Birth = rectify ? { ...birth, local_datetime: `${eventDate}T12:00:00` } : moving;
  const gochara = useLive(tab === "transits" ? JSON.stringify([subject, transitAt]) : null,
    () => analysis.transits(subject, transitAt), 250);
  const tverses = useLive(tab === "transits" ? JSON.stringify([subject, transitAt.local_datetime.slice(0, 10), astrologerView]) : null,
    () => transitVerses.cards(subject, transitAt, astrologerView), 250);
  const dashas = useLive(tab === "dashas" ? JSON.stringify([subject, dashaSystem]) : null,
    () => analysis.dashas(subject, dashaSystem), 250);
  // Readings: the current-period scope uses the event date (rectify) or the ribbon's date (transit).
  const readingDate = rectify ? eventDate : formatLocal(momentMs).slice(0, 10);
  const reading = useLive(tab === "readings"
    ? JSON.stringify([subject, readingTopic, readingScope === "period" ? readingDate : null, lang]) : null,
  () => readings.reading(subject, readingTopic, readingScope === "period" ? readingDate : null), 250);
  const pverses = useLive(tab === "dashas" ? JSON.stringify([subject, readingDate, astrologerView]) : null,
    () => periodVerses.cards(subject, readingDate, astrologerView), 250);
  const verses = useLive(tab === "readings" && readingKind === "verses"
    ? JSON.stringify([subject, astrologerView]) : null, () => classical.cards(subject, astrologerView), 250);
  const verdictKey = (factor: string) => `${name}|${readingTopic}|${factor}`;
  function giveVerdict(factor: string, verdict: Verdict) {
    setVerdicts((v) => ({ ...v, [verdictKey(factor)]: verdict }));
    readings.feedback({ topic: readingTopic, factor, verdict, chart_id: savedId, birth: subject }).catch(() => {});
  }
  const subjectChart = rectify ? chart_ : natal.data;
  const birthUtc = toUtcIso(parseLocal(subject.local_datetime), subject.utc_offset_hours) + "Z";
  const refUtc = (rectify ? `${eventDate}T12:00:00` : toUtcIso(momentMs, birth.utc_offset_hours)) + "Z";

  function switchMode(m: Mode) {
    setMode(m);
    setOffset(0);
    setRange(m === "rectify" ? DEFAULT_RECTIFY_RANGE : TRANSIT_RANGES[1]);
    if (m === "transit") setTransitBase(Date.now());
  }

  const chart = live.data;
  const left = useMemo(() => {
    const c = mode === "rectify" ? chart : natal.data;
    const pl = c ? placements(c, 1) : null;
    return c && pl ? { ...pl, degrees: degreesOf(c) } : null;
  }, [mode, chart, natal.data]);
  // While a newly chosen varga loads, keep showing the last chart that could be drawn.
  const lastRight = useRef<{ mode: Mode; r: NonNullable<ReturnType<typeof placements>> } | null>(null);
  const right = useMemo(() => {
    let r: ReturnType<typeof placements> = null;
    if (chart && mode === "rectify") r = placements(chart, varga);
    else if (chart && natal.data) {
      // Gochara: today's planets in the natal houses.
      const pl = placements(chart, 1);
      r = pl ? { lagnaSign: natal.data.lagna.sign, bySign: pl.bySign } : null;
    }
    if (r) lastRight.current = { mode, r };
    return r ?? (lastRight.current?.mode === mode ? lastRight.current.r : null);
  }, [mode, chart, natal.data, varga]);

  const error = live.error || natal.error;
  const nudges = mode === "rectify"
    ? [-600, -60, -10, 10, 60, 600]
    : range.id === "12y" ? [-30 * 86400, -86400, 86400, 30 * 86400] : [-86400, -3600, 3600, 86400];

  const shown = mode === "rectify" ? chart : natal.data;
  const running = dasha.data?.running ?? [];

  return (
    <>
    <header className="app-bar">
      <div className="brand">
        {/* The 27 nakshatras around the Moon's path, with the bindu at the centre. */}
        <svg className="brand-mark" width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
          <circle cx="15" cy="15" r="12" fill="none" stroke="var(--haldi)" strokeWidth="3" strokeDasharray="0.9 1.893" />
          <circle cx="15" cy="15" r="5.5" fill="none" stroke="var(--ink)" strokeWidth="1.2" />
          <circle cx="15" cy="15" r="1.6" fill="var(--sindoor)" />
        </svg>
        <span className="brand-name">JyotishNet</span>
        <span className="brand-tag">{t("Jyotisha workbench")}</span>
      </div>
      <div className="bar-end">
        <div role="group" aria-label={t("Language")} className="lang-switch">
          {LANGS.map((l) => (
            <button key={l.id} type="button" lang={l.id} aria-pressed={lang === l.id}
              onClick={() => setLangState(l.id)}>{l.label}</button>
          ))}
        </div>
        <span className="bar-sep" aria-hidden="true">॥</span>
        <AboutBox />
      </div>
    </header>
    <main className="bench">
      <div className="bench-body">
        <aside className="native">
          <div className="title-block">
            <p className="eyebrow">{t("Birth chart")}</p>
            <h1>{name}</h1>
            <p className="birth-line">
              {t("Born {when} local time", { when: prettyLocal(parseLocal(birth.local_datetime)) })},
              {" "}{Math.abs(birth.latitude).toFixed(2)}° {birth.latitude >= 0 ? t("N") : t("S")},
              {" "}{Math.abs(birth.longitude).toFixed(2)}° {birth.longitude >= 0 ? t("E") : t("W")}
              {(mode === "rectify" ? chart : natal.data) &&
                t(", ayanamsa {deg}° (Lahiri)", { deg: (mode === "rectify" ? chart : natal.data)!.ayanamsa.toFixed(4) })}
              {chart?.source && (
                <span className="engine-note" data-engine={chart.source}
                  title={chart.source === "browser"
                    ? t("Swiss Ephemeris running in this browser (WebAssembly); same results as the API")
                    : t("The browser engine could not start; charts come from the API")}>
                  {" "}· {chart.source === "browser" ? t("computed in this browser") : t("computed by the API")}
                </span>
              )}
            </p>
            {stab && <StabilityLine stab={stab} />}
            {shown && (
              <dl className="key-facts">
                <div>
                  <dt>{grahaName("La")}</dt>
                  <dd className="kf-main">{signName(shown.lagna.sign)} {dms(shown.lagna.degree)}
                    {stab && <StabilityBadge vote={stab.lagna["1"]} k={stab.k} windowMin={stab.window_min} name={signOf} />}</dd>
                  <dd>{term(shown.lagna.nakshatra)}</dd>
                </div>
                <div>
                  <dt>{grahaName("Mo")}</dt>
                  <dd className="kf-main">{signName(shown.grahas.Mo.sign)} {dms(shown.grahas.Mo.degree)}
                    {stab && <StabilityBadge vote={stab.grahas.Mo["1"]} k={stab.k} windowMin={stab.window_min} name={signOf} />}</dd>
                  <dd>{term(shown.grahas.Mo.nakshatra)} {shown.grahas.Mo.pada}</dd>
                </div>
                {running.length > 1 && (
                  <div>
                    <dt>{t("Mahadasha")}</dt>
                    <dd className="kf-main">{grahaName(running[0].lord)}</dd>
                    <dd>{t("Antardasha")}: {grahaName(running[1].lord)}</dd>
                  </div>
                )}
              </dl>
            )}
            {lang !== "en" && (
              <p className="muted small lang-note">
                {t("Book titles in source citations and the checks' technical details stay in English.")}
              </p>
            )}
          </div>
          <details className="edit-birth">
            <summary>{t("Change birth details")}</summary>
            <BirthForm key={`${name}-${birth.local_datetime}`} name={name} birth={birth}
              onSubmit={(n, b, preset) => {
                // A preset is another person: detach the saved chart so its events stay its own.
                if (preset) remember(null);
                setName(n); setBirth(b); setOffset(0);
              }} />
          </details>
          {shown && <GrahaList chart={shown} />}
        </aside>
        <div className="sky">
        <nav className="mode-bar" aria-label={t("What the slider moves")}>
          <div role="group" aria-label={t("Mode")} className="segmented">
            <button type="button" aria-pressed={mode === "rectify"} onClick={() => switchMode("rectify")}>
              {t("Rectify birth time")}
            </button>
            <button type="button" aria-pressed={mode === "transit"} onClick={() => switchMode("transit")}>
              {t("Transits")}
            </button>
          </div>
          <div role="group" aria-label={t("Chart style")} className="segmented quiet">
            <button type="button" aria-pressed={style === "north"} onClick={() => setStyle("north")}>{t("North Indian")}</button>
            <button type="button" aria-pressed={style === "south"} onClick={() => setStyle("south")}>{t("South Indian")}</button>
          </div>
        </nav>

        <TimeRibbon value={offset} onChange={setOffset} range={range}
          ranges={mode === "rectify" ? RECTIFY_RANGES : TRANSIT_RANGES}
          onRange={(r) => { setRange(r); setOffset((o) => Math.max(-r.seconds, Math.min(r.seconds, o))); }}
          momentMs={momentMs}
          boundaries={mode === "rectify" ? bounds.data?.changes ?? [] : []}
          highlightKeys={mode === "rectify"
            ? [{ key: "D1.lagna", label: t("the Lagna"), strong: true },
               { key: `D${varga}.lagna`, label: t("the D{n} Lagna", { n: varga }), strong: false }]
            : []}
          nudges={nudges} zeroLabel={mode === "rectify" ? t("recorded time") : t("now")}
          curve={rectify && events.length ? curve.data : null}
          trackLabel={rectify && events.length ? (
            <>
              <strong>{t("Life-event fit")}</strong>
              <div className="lane-sub">
                {ruleSet === "classical" ? t("classical rules") : t("modern rules")}
                {fitSig && <> · <span className={`sig ${fitSig.verdict.replace(/ /g, "-")}`}>{fitSig.verdict === "unlikely by chance"
                  ? t("unlikely by chance") : fitSig.verdict === "weak" ? t("weak") : t("no signal")} (p = {fitSig.p_value.toFixed(2)})</span></>}
              </div>
            </>
          ) : undefined}
          lanes={rectify && events.length && vargaFit.data && Math.abs(vargaFit.data.window_min * 60 - range.seconds) < 1 ? (
            <VargaLanes fit={vargaFit.data} seconds={range.seconds} step={range.step} value={offset}
              onChange={setOffset} eventNames={eventNames} />
          ) : undefined} />

        {error && (
          <p className="service-error" role="alert">
            {t("The calculation service did not answer ({error}). Start it with", { error: String(error) })}
            {" "}<code>uvicorn jyotishnet_api.main:app --port 8000</code> {t("and try again.")}
          </p>
        )}

        <section className="charts" aria-live="off">
          {left && (
            <ChartCard title={mode === "rectify" ? t("Rasi (D1)") : t("Birth chart (D1)")} style={style}
              lagnaSign={left.lagnaSign} bySign={left.bySign} degrees={left.degrees} centre={t("Rasi")}
              badge={stab && <StabilityBadge vote={stab.lagna["1"]} k={stab.k} windowMin={stab.window_min} name={signOf} />} />
          )}
          {right && (
            mode === "rectify" ? (
              <ChartCard title={`D${varga}`} style={style} lagnaSign={right.lagnaSign} bySign={right.bySign}
                varga={varga} onVarga={setVarga} centre={`D${varga}`}
                badge={stab && <StabilityBadge vote={stab.lagna[String(varga)]} k={stab.k} windowMin={stab.window_min} name={signOf} />} />
            ) : (
              <ChartCard title={t("Transits over the birth chart")} style={style} lagnaSign={right.lagnaSign}
                bySign={right.bySign} note={prettyDate(toUtcIso(momentMs, birth.utc_offset_hours) + "Z")}
                centre={t("Gochara")} />
            )
          )}
          {!left && !error && <p className="muted">{t("Casting the chart…")}</p>}
        </section>
        </div>
      </div>

      <LibraryPanel name={name} birth={birth} events={events} savedId={savedId}
        eventNames={Object.fromEntries(rules.map((r) => [r.id, eventName(r.id, r.name)]))}
        onOpen={openSaved} onSaved={(c) => remember(c)} onForget={() => remember(null)} />

      {rectify && (
        <EventPanel rules={rules} events={events} loading={checks.loading || curve.loading}
          storedWith={savedId !== null ? savedName : null} saveError={eventSaveError}
          ruleSet={ruleSet} onRuleSet={setRuleSet}
          checks={events.length ? checks.data?.checks ?? null : null}
          helps={events.length ? curve.data?.helps_decide ?? null : null}
          onAdd={(e) => saveEvents([...events, e])}
          onRemove={(i) => saveEvents(events.filter((_, j) => j !== i))} />
      )}
      {rectify && events.length > 0 && (
        <VargaEvidence fit={vargaFit.data} loading={vargaFit.loading} eventNames={eventNames} />
      )}

      <AnalysisTabs tab={tab} onTab={setTab}
        busy={canvas.loading || yogas.loading || av.loading || sb.loading || vim.loading || dashas.loading || gochara.loading || reading.loading || verses.loading || tverses.loading || pverses.loading}>
        {tab === "positions" && (
          <div className="details">
            {chart && (
              <div className="table-wrap">
                <h2>{mode === "rectify" ? t("Positions at this birth time") : t("Transit positions")}</h2>
                <PlanetTable chart={chart} varga={varga} stab={rectify ? stab : null} />
                <SpecialPoints chart={chart} />
                <JaiminiPoints chart={chart} />
                {panchanga.data && <PanchangaPanel p={panchanga.data} />}
              </div>
            )}
            <DashaPanel running={dasha.data?.running ?? null} loading={dasha.loading}
              date={mode === "rectify" ? eventDate : dashaAt.slice(0, 10)}
              onDate={mode === "rectify" ? setEventDate : undefined} />
          </div>
        )}
        {tab === "vargas" && (
          <VargaCanvas chart={canvas.data ?? null} vargas={canvasVargas} onVargas={setCanvasVargas} style={style} stab={stab} />
        )}
        {tab === "yogas" && (yogas.data
          ? <YogaView yogas={yogas.data.yogas} options={yogaOptions} onOptions={setYogaOptions} stab={stab} />
          : <p className="muted">{t("Finding yogas…")}</p>)}
        {tab === "readings" && (
          <div className="segmented quiet reading-kind" role="group" aria-label={t("Kind of reading")}>
            <button type="button" aria-pressed={readingKind === "rules"} onClick={() => setReadingKind("rules")}>{t("Ranked factors by topic")}</button>
            <button type="button" aria-pressed={readingKind === "verses"} onClick={() => setReadingKind("verses")}>{t("Classical verses (BPHS)")}</button>
          </div>
        )}
        {tab === "readings" && readingKind === "verses" && (
          <ClassicalView birth={subject} data={verses.data ?? null} loading={verses.loading}
            astrologer={astrologerView} onAstrologer={setAstrologerView} />
        )}
        {tab === "readings" && readingKind === "rules" && (
          <ReadingView topics={readingTopics} topic={readingTopic} onTopic={setReadingTopic}
            scope={readingScope} onScope={setReadingScope} dateLabel={prettyDate(`${readingDate}T12:00:00Z`)}
            reading={reading.data ?? null} loading={reading.loading}
            verdicts={Object.fromEntries((reading.data?.factors ?? []).filter((f) => verdicts[verdictKey(f.key)])
              .map((f) => [f.key, verdicts[verdictKey(f.key)]]))}
            onVerdict={giveVerdict} />
        )}
        {tab === "ashtakavarga" && (av.data && subjectChart
          ? <AshtakavargaView av={av.data} lagnaSign={subjectChart.lagna.sign} />
          : <p className="muted">{t("Counting bindus…")}</p>)}
        {tab === "shadbala" && (sb.data ? (
          <>
            <ShadbalaView sb={sb.data} />
            {vim.data && <VimshopakaView v={vim.data} weights={vimWeights} onWeights={setVimWeights} />}
          </>
        ) : <p className="muted">{t("Working out strengths…")}</p>)}
        {tab === "transits" && (gochara.data
          ? <GocharaView tr={gochara.data} when={rectify ? t("the event date ({date})", { date: prettyDate(`${eventDate}T12:00:00Z`) }) : transitAt.local_datetime.replace("T", " ")} />
          : <p className="muted">{t("Working out transits…")}</p>)}
        {tab === "transits" && (
          <TransitVersesView birth={subject} transit={transitAt} data={tverses.data ?? null} loading={tverses.loading}
            astrologer={astrologerView} onAstrologer={setAstrologerView} />
        )}
        {tab === "dashas" && (dashas.data
          ? <DashaTimeline system={dashaSystem} onSystem={setDashaSystem} periods={dashas.data.periods}
              applicable={dashas.data.applicable} birthIso={birthUtc} refIso={refUtc}
              refLabel={rectify ? t("the event date ({date})", { date: prettyDate(refUtc) }) : t("the transit date ({date})", { date: prettyDate(refUtc) })} />
          : <p className="muted">{t("Laying out the periods…")}</p>)}
        {tab === "dashas" && (
          <PeriodVersesView birth={subject} on={readingDate} data={pverses.data ?? null} loading={pverses.loading}
            astrologer={astrologerView} onAstrologer={setAstrologerView} />
        )}
      </AnalysisTabs>
      {rectify && <IndicativePanel periods={indicative.data?.periods ?? null} loading={indicative.loading}
        ruleSet={ruleSet} />}
    </main>
    </>
  );
}
