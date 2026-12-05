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
import { analysis, api, Birth, Boundary, btr, Chart, DashaSystem, DEFAULT_YOGA_OPTIONS, EventRule, library, LifeEvent, RuleSet, readings, ReadingTopic, classical, transitVerses, periodVerses, PeriodDepth,
  SavedChart, YogaOptions } from "@/lib/api";
import { VargaEvidence, VargaLanes } from "@/components/VargaEvidence";
import { VimshopakaView } from "@/components/VimshopakaView";
import { EventPanel } from "@/components/EventPanel";
import { CHART_TABS, TabId, Tabs, Workspace, WORKSPACES } from "@/components/AnalysisTabs";
import { YogaView } from "@/components/YogaView";
import { ReadingScope, ReadingView, Verdict } from "@/components/ReadingView";
import { ClassicalView } from "@/components/ClassicalView";
import { TransitVersesView } from "@/components/TransitVersesView";
import { PeriodVersesView } from "@/components/PeriodVersesView";
import { AshtakavargaView } from "@/components/AshtakavargaView";
import { ShadbalaView } from "@/components/ShadbalaView";
import { DashaTimeline } from "@/components/DashaTimeline";
import { IndicativePanel } from "@/components/IndicativePanel";
import { AboutBox } from "@/components/AboutBox";
import { ModelSettings } from "@/components/ModelSettings";
import { dms, GRAHA_ORDER, placements } from "@/lib/jyotish";
import { PRESETS } from "@/lib/presets";
import { describeOffset, formatLocal, parseLocal, prettyDate, prettyLocal, toUtcIso } from "@/lib/time";
import { useLive } from "@/lib/useLive";
import { isLang, Lang, LANG_KEY, LANGS, N, setLang, t } from "@/lib/i18n";
import { eventName, grahaName, signName, term } from "@/lib/vocab";
import type { ChartStyle } from "@/components/ChartFigure";

function degreesOf(c: Chart): Record<string, number> {
  return Object.fromEntries(GRAHA_ORDER.filter((k) => c.grahas[k]).map((k) => [k, c.grahas[k].degree]));
}

const LAST_CHART_KEY = "jyotishnet.lastChart";
const WORKSPACE_KEY = "jyotishnet.workspace";
const TIMING_TABS: { id: "dashas" | "transits"; label: string }[] = [
  { id: "dashas", label: N("Dashas") }, { id: "transits", label: N("Transits") },
];
const isWorkspace = (s: string | null): s is Workspace => WORKSPACES.some((w) => w.id === s);
const HOUR = 3600_000;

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
  const [ws, setWs] = useState<Workspace>("chart");
  useEffect(() => {
    try { const s = localStorage.getItem(WORKSPACE_KEY); if (isWorkspace(s)) setWs(s); } catch { /* storage unavailable */ }
  }, []);
  function openWorkspace(w: Workspace) {
    setWs(w);
    try { localStorage.setItem(WORKSPACE_KEY, w); } catch { /* storage unavailable */ }
  }
  const [name, setName] = useState(PRESETS[0].name);
  const [birth, setBirth] = useState<Birth>(PRESETS[0].birth);
  // Rectification: a trial birth time, as seconds from the recorded one. Every workspace uses it.
  const [rectOffset, setRectOffset] = useState(0);
  const [rectRange, setRectRange] = useState<RibbonRange>(DEFAULT_RECTIFY_RANGE);
  // The reading date: one value for the dashas, transits and period readings. The timing
  // slider moves it from a base (UTC ms) chosen in the header.
  const [timeBase, setTimeBase] = useState(() => Date.now());
  const [timeOffset, setTimeOffset] = useState(0);
  const [timeRange, setTimeRange] = useState<RibbonRange>(TRANSIT_RANGES[1]);
  const [varga, setVarga] = useState(9);
  const [style, setStyle] = useState<ChartStyle>("north");
  const [rules, setRules] = useState<EventRule[]>([]);
  const [tab, setTab] = useState<TabId>("positions");
  const [timingTab, setTimingTab] = useState<"dashas" | "transits">("dashas");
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
  const [readingKind, setReadingKind] = useState<"rules" | "verses">("verses");
  const [astrologerView, setAstrologerView] = useState(false);
  const [periodDepth, setPeriodDepth] = useState<PeriodDepth>(3);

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
    remember(c); setName(c.name); setBirth(c.birth); setEvents(c.events); setRectOffset(0); setEventSaveError("");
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

  // The chart being studied: the recorded birth time moved by the rectification slider.
  const recordedMs = parseLocal(birth.local_datetime);
  const subjectMs = recordedMs + rectOffset * 1000;
  const subject: Birth = { ...birth, local_datetime: formatLocal(subjectMs) };
  const subjectKey = JSON.stringify(subject);
  // The reading moment, as wall-clock time where the native was born (as the transit charts have always used).
  const timeMs = timeBase + birth.utc_offset_hours * HOUR + timeOffset * 1000;
  const day = formatLocal(timeMs).slice(0, 10);
  const transitAt: Birth = { ...birth, local_datetime: formatLocal(timeMs) };
  function setDay(d: string) {
    setTimeBase(parseLocal(`${d}T12:00:00`) - birth.utc_offset_hours * HOUR);
    setTimeOffset(0);
  }
  function toToday() { setTimeBase(Date.now()); setTimeOffset(0); }

  const rectify = ws === "rectify";
  const timing = ws === "timing";
  const live = useLive(JSON.stringify([subject, varga]), () => api.chart(subject, [1, varga]));
  const chart = live.data;
  const transitChart = useLive(timing ? JSON.stringify(transitAt) : null, () => api.chart(transitAt, [1]));
  const dasha = useLive(JSON.stringify([subject, day]), () => api.runningDasha(subject, `${day}T12:00:00`), 250);
  const bounds = useLive(rectify ? JSON.stringify([birth, varga]) : null, () => api.boundaries(birth, 120, [1, varga]));

  const evKey = JSON.stringify(events);
  const checks = useLive(rectify && events.length ? JSON.stringify([subject, evKey, ruleSet, lang]) : null,
    () => btr.check(subject, events, ruleSet), 120);
  const windowMin = Math.min(rectRange.seconds / 60, 120);
  const curve = useLive(rectify && events.length ? JSON.stringify([birth, evKey, windowMin, ruleSet]) : null,
    () => btr.curve(birth, events, windowMin, windowMin <= 30 ? 30 : 60, ruleSet), 300);
  // Which sign of each varga's Lagna the events support, across the ribbon's window
  // (drawn as rows under the ribbon's fit curve, on the same time scale).
  const vargaFit = useLive(rectify && events.length ? JSON.stringify([birth, evKey, windowMin]) : null,
    () => btr.vargas(birth, events, windowMin), 300);
  const eventNames = Object.fromEntries(rules.map((r) => [r.id, eventName(r.id, r.name)]));
  const fitSig = curve.data?.significance ?? null;
  const indicative = useLive(rectify ? JSON.stringify([subject, ruleSet, lang]) : null,
    () => btr.indicative(subject, ruleSet), 250);

  const chartWs = ws === "chart";
  const yogas = useLive(chartWs && tab === "yogas" ? JSON.stringify([subject, yogaOptions, lang]) : null,
    () => analysis.yogas(subject, yogaOptions), 200);
  const av = useLive(chartWs && tab === "ashtakavarga" ? subjectKey : null, () => analysis.ashtakavarga(subject), 200);
  const sb = useLive(chartWs && tab === "shadbala" ? subjectKey : null, () => analysis.shadbala(subject), 200);
  const vim = useLive(chartWs && tab === "shadbala" ? JSON.stringify([subject, vimWeights]) : null,
    () => analysis.vimshopaka(subject, vimWeights), 200);
  const canvas = useLive(chartWs && tab === "vargas" ? JSON.stringify([subject, canvasVargas]) : null,
    () => api.chart(subject, canvasVargas));
  const panchanga = useLive(chartWs && tab === "positions" ? subjectKey : null, () => analysis.panchanga(subject), 250);

  const gochara = useLive(timing ? JSON.stringify([subject, transitAt]) : null,
    () => analysis.transits(subject, transitAt), 250);
  const tverses = useLive(timing ? JSON.stringify([subject, day, astrologerView]) : null,
    () => transitVerses.cards(subject, transitAt, astrologerView), 250);
  const dashas = useLive(timing ? JSON.stringify([subject, dashaSystem]) : null,
    () => analysis.dashas(subject, dashaSystem), 250);
  // Sookshma and Prana periods last days or hours: those depths read the ribbon's moment, not the day
  const periodAt = periodDepth >= 4 ? toUtcIso(timeMs, birth.utc_offset_hours).slice(0, 16) : undefined;
  const pverses = useLive(timing ? JSON.stringify([subject, day, astrologerView, periodDepth, periodAt]) : null,
    () => periodVerses.cards(subject, day, astrologerView, periodDepth, periodAt), 250);

  const reading = useLive(ws === "reading" && readingKind === "rules"
    ? JSON.stringify([subject, readingTopic, readingScope === "period" ? day : null, lang]) : null,
  () => readings.reading(subject, readingTopic, readingScope === "period" ? day : null), 250);
  const verses = useLive(ws === "reading" && readingKind === "verses"
    ? JSON.stringify([subject, astrologerView]) : null, () => classical.cards(subject, astrologerView), 250);
  const verdictKey = (factor: string) => `${name}|${readingTopic}|${factor}`;
  function giveVerdict(factor: string, verdict: Verdict) {
    setVerdicts((v) => ({ ...v, [verdictKey(factor)]: verdict }));
    readings.feedback({ topic: readingTopic, factor, verdict, chart_id: savedId, birth: subject }).catch(() => {});
  }
  const birthUtc = toUtcIso(subjectMs, subject.utc_offset_hours) + "Z";
  const refUtc = toUtcIso(timeMs, birth.utc_offset_hours) + "Z";

  // Sub-period changes near the reading date, as marks on the timing slider.
  const dashaTicks: Boundary[] = useMemo(() =>
    (dashas.data?.periods ?? []).flatMap((p) => p.children ?? []).map((c) => ({
      key: "subperiod", offset_min: (Date.parse(c.start) - timeBase) / 60_000, utc: c.start, before: 0, after: 0,
    })).filter((b) => Math.abs(b.offset_min * 60) <= timeRange.seconds),
  [dashas.data, timeBase, timeRange]);

  const left = useMemo(() => {
    const pl = chart ? placements(chart, 1) : null;
    return chart && pl ? { ...pl, degrees: degreesOf(chart) } : null;
  }, [chart]);
  // While a newly chosen varga loads, keep showing the last chart that could be drawn.
  const lastRight = useRef<NonNullable<ReturnType<typeof placements>> | null>(null);
  const right = useMemo(() => {
    const r = chart ? placements(chart, varga) : null;
    if (r) lastRight.current = r;
    return r ?? lastRight.current;
  }, [chart, varga]);
  const gocharaChart = useMemo(() => {
    const pl = transitChart.data ? placements(transitChart.data, 1) : null;
    return pl && chart ? { lagnaSign: chart.lagna.sign, bySign: pl.bySign } : null;
  }, [transitChart.data, chart]);

  const error = live.error;
  const running = dasha.data?.running ?? [];
  const timingNudges = timeRange.id === "12y" ? [-30 * 86400, -86400, 86400, 30 * 86400] : [-86400, -3600, 3600, 86400];

  const styleSwitch = (
    <div role="group" aria-label={t("Chart style")} className="segmented quiet">
      <button type="button" aria-pressed={style === "north"} onClick={() => setStyle("north")}>{t("North Indian")}</button>
      <button type="button" aria-pressed={style === "south"} onClick={() => setStyle("south")}>{t("South Indian")}</button>
    </div>
  );
  const charts = (
    <section className="charts" aria-live="off">
      {left && (
        <ChartCard title={t("Rasi (D1)")} style={style} lagnaSign={left.lagnaSign} bySign={left.bySign}
          degrees={left.degrees} centre={t("Rasi")} />
      )}
      {right && (
        <ChartCard title={`D${varga}`} style={style} lagnaSign={right.lagnaSign} bySign={right.bySign}
          varga={varga} onVarga={setVarga} centre={`D${varga}`} />
      )}
      {!left && !error && <p className="muted">{t("Casting the chart…")}</p>}
    </section>
  );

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
        <ModelSettings />
        <AboutBox />
      </div>
    </header>
    <main className="bench">
      <section className="person" aria-label={t("Birth chart")}>
        <div className="person-id">
          <h1>{name}</h1>
          <p className="birth-line">
            {t("Born {when} local time", { when: prettyLocal(recordedMs) })},
            {" "}{Math.abs(birth.latitude).toFixed(2)}° {birth.latitude >= 0 ? t("N") : t("S")},
            {" "}{Math.abs(birth.longitude).toFixed(2)}° {birth.longitude >= 0 ? t("E") : t("W")}
            {chart && t(", ayanamsa {deg}° (Lahiri)", { deg: chart.ayanamsa.toFixed(4) })}
            {chart?.source && (
              <span className="engine-note" data-engine={chart.source}
                title={chart.source === "browser"
                  ? t("Swiss Ephemeris running in this browser (WebAssembly); same results as the API")
                  : t("The browser engine could not start; charts come from the API")}>
                {" "}· {chart.source === "browser" ? t("computed in this browser") : t("computed by the API")}
              </span>
            )}
          </p>
          {rectOffset !== 0 && (
            <p className="trial-time">
              {t("Using the trial birth time {when} ({off})", { when: prettyLocal(subjectMs), off: describeOffset(rectOffset) })}
              {" "}<button type="button" className="link-button" onClick={() => setRectOffset(0)}>{t("Back to the recorded time")}</button>
            </p>
          )}
        </div>
        {chart && (
          <dl className="key-facts">
            <div>
              <dt>{grahaName("La")}</dt>
              <dd className="kf-main">{signName(chart.lagna.sign)} {dms(chart.lagna.degree)}</dd>
              <dd>{term(chart.lagna.nakshatra)}</dd>
            </div>
            <div>
              <dt>{grahaName("Mo")}</dt>
              <dd className="kf-main">{signName(chart.grahas.Mo.sign)} {dms(chart.grahas.Mo.degree)}</dd>
              <dd>{term(chart.grahas.Mo.nakshatra)} {chart.grahas.Mo.pada}</dd>
            </div>
            <div>
              <dt>{t("Mahadasha")}</dt>
              {running.length > 1 ? <>
                <dd className="kf-main">{grahaName(running[0].lord)}</dd>
                <dd>{t("Antardasha")}: {grahaName(running[1].lord)}</dd>
              </> : <dd className="kf-main">–</dd>}
            </div>
          </dl>
        )}
        <div className="person-controls">
          <label className="field reading-date">
            <span>{t("Reading for")}</span>
            <input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
          </label>
          <button type="button" className="quiet-button" onClick={toToday}>{t("Today")}</button>
          <label className="check astrologer-switch"
            title={t("Astrologer's view: also results kept out of readings (sensitive, check only)")}>
            <input type="checkbox" checked={astrologerView} onChange={(e) => setAstrologerView(e.target.checked)} />
            <span>{t("Astrologer's view")}</span>
          </label>
        </div>
        <div className="person-more">
          <details className="edit-birth">
            <summary>{t("Change birth details")}</summary>
            <BirthForm key={`${name}-${birth.local_datetime}`} name={name} birth={birth}
              onSubmit={(n, b, preset) => {
                // A preset is another person: detach the saved chart so its events stay its own.
                if (preset) remember(null);
                setName(n); setBirth(b); setRectOffset(0);
              }} />
          </details>
          <LibraryPanel name={name} birth={birth} events={events} savedId={savedId} eventNames={eventNames}
            onOpen={openSaved} onSaved={(c) => remember(c)} onForget={() => remember(null)} />
        </div>
        {lang !== "en" && (
          <p className="muted small lang-note">
            {t("Book titles in source citations and the checks' technical details stay in English.")}
          </p>
        )}
      </section>

      {error && (
        <p className="service-error" role="alert">
          {t("The calculation service did not answer ({error}). Start it with", { error: String(error) })}
          {" "}<code>uvicorn jyotishnet_api.main:app --port 8000</code> {t("and try again.")}
        </p>
      )}

      <Tabs tabs={WORKSPACES} tab={ws} onTab={openWorkspace} label={t("Workspaces")} id="ws" className="workspaces">
        {chartWs && (
          <div className="ws-body">
            <div className="charts-row">{charts}{styleSwitch}</div>
            <Tabs tabs={CHART_TABS} tab={tab} onTab={setTab} label={t("Analysis")} id="chart"
              busy={canvas.loading || yogas.loading || av.loading || sb.loading || vim.loading}>
              {tab === "positions" && chart && (
                <div className="table-wrap">
                  <PlanetTable chart={chart} varga={varga} />
                  <SpecialPoints chart={chart} />
                  <JaiminiPoints chart={chart} />
                  {panchanga.data && <PanchangaPanel p={panchanga.data} />}
                </div>
              )}
              {tab === "vargas" && (
                <VargaCanvas chart={canvas.data ?? null} vargas={canvasVargas} onVargas={setCanvasVargas} style={style} />
              )}
              {tab === "yogas" && (yogas.data
                ? <YogaView yogas={yogas.data.yogas} options={yogaOptions} onOptions={setYogaOptions} />
                : <p className="muted">{t("Finding yogas…")}</p>)}
              {tab === "ashtakavarga" && (av.data && chart
                ? <AshtakavargaView av={av.data} lagnaSign={chart.lagna.sign} />
                : <p className="muted">{t("Counting bindus…")}</p>)}
              {tab === "shadbala" && (sb.data ? (
                <>
                  <ShadbalaView sb={sb.data} />
                  {vim.data && <VimshopakaView v={vim.data} weights={vimWeights} onWeights={setVimWeights} />}
                </>
              ) : <p className="muted">{t("Working out strengths…")}</p>)}
            </Tabs>
          </div>
        )}

        {ws === "reading" && (
          <div className="ws-body">
            <div className="segmented quiet reading-kind" role="group" aria-label={t("Kind of reading")}>
              <button type="button" aria-pressed={readingKind === "verses"} onClick={() => setReadingKind("verses")}>{t("Classical texts, by topic")}</button>
              <button type="button" aria-pressed={readingKind === "rules"} onClick={() => setReadingKind("rules")}>{t("Ranked factors by topic")}</button>
            </div>
            {readingKind === "verses" && <ClassicalView birth={subject} data={verses.data ?? null} loading={verses.loading} />}
            {readingKind === "rules" && (
              <ReadingView topics={readingTopics} topic={readingTopic} onTopic={setReadingTopic}
                scope={readingScope} onScope={setReadingScope} dateLabel={prettyDate(`${day}T12:00:00Z`)}
                reading={reading.data ?? null} loading={reading.loading}
                verdicts={Object.fromEntries((reading.data?.factors ?? []).filter((f) => verdicts[verdictKey(f.key)])
                  .map((f) => [f.key, verdicts[verdictKey(f.key)]]))}
                onVerdict={giveVerdict} />
            )}
          </div>
        )}

        {timing && (
          <div className="ws-body">
            <TimeRibbon value={timeOffset} onChange={setTimeOffset} range={timeRange} ranges={TRANSIT_RANGES}
              onRange={(r) => { setTimeRange(r); setTimeOffset((o) => Math.max(-r.seconds, Math.min(r.seconds, o))); }}
              momentMs={timeMs} boundaries={dashaTicks}
              highlightKeys={[{ key: "subperiod", label: t("the sub-period"), strong: true }]}
              legend={t("Marks show where a sub-period begins.")}
              nudges={timingNudges} zeroLabel={t("the date set above")} />
            <div className="timing-top">
              <DashaPanel running={dasha.data?.running ?? null} loading={dasha.loading} date={day} />
              <div className="timing-sky">
                <div className="ws-bar">{styleSwitch}</div>
                {gocharaChart && (
                  <ChartCard title={t("Transits over the birth chart")} style={style} lagnaSign={gocharaChart.lagnaSign}
                    bySign={gocharaChart.bySign} note={prettyDate(refUtc)} centre={t("Gochara")} />
                )}
              </div>
            </div>
            <Tabs tabs={TIMING_TABS} tab={timingTab} onTab={setTimingTab} label={t("Timing")} id="timing"
              busy={dashas.loading || pverses.loading || gochara.loading || tverses.loading}>
              {timingTab === "dashas" && (
                <>
                  {dashas.data
                    ? <DashaTimeline system={dashaSystem} onSystem={setDashaSystem} periods={dashas.data.periods}
                        applicable={dashas.data.applicable} birthIso={birthUtc} refIso={refUtc}
                        refLabel={t("the reading date ({date})", { date: prettyDate(refUtc) })} />
                    : <p className="muted">{t("Laying out the periods…")}</p>}
                  <PeriodVersesView birth={subject} on={day} at={periodAt} data={pverses.data ?? null} loading={pverses.loading}
                    depth={periodDepth} onDepth={setPeriodDepth} />
                </>
              )}
              {timingTab === "transits" && (
                <>
                  <TransitVersesView birth={subject} transit={transitAt} data={tverses.data ?? null} loading={tverses.loading} />
                  {gochara.data
                    ? <GocharaView tr={gochara.data} when={transitAt.local_datetime.replace("T", " ")} />
                    : <p className="muted">{t("Working out transits…")}</p>}
                </>
              )}
            </Tabs>
          </div>
        )}

        {rectify && (
          <div className="ws-body">
            <TimeRibbon value={rectOffset} onChange={setRectOffset} range={rectRange} ranges={RECTIFY_RANGES}
              onRange={(r) => { setRectRange(r); setRectOffset((o) => Math.max(-r.seconds, Math.min(r.seconds, o))); }}
              momentMs={subjectMs} boundaries={bounds.data?.changes ?? []}
              highlightKeys={[{ key: "D1.lagna", label: t("the Lagna"), strong: true },
                { key: `D${varga}.lagna`, label: t("the D{n} Lagna", { n: varga }), strong: false }]}
              nudges={[-600, -60, -10, 10, 60, 600]} zeroLabel={t("recorded time")}
              curve={events.length ? curve.data : null}
              trackLabel={events.length ? (
                <>
                  <strong>{t("Life-event fit")}</strong>
                  <div className="lane-sub">
                    {ruleSet === "classical" ? t("classical rules") : t("modern rules")}
                    {fitSig && <> · <span className={`sig ${fitSig.verdict.replace(/ /g, "-")}`}>{fitSig.verdict === "unlikely by chance"
                      ? t("unlikely by chance") : fitSig.verdict === "weak" ? t("weak") : t("no signal")} (p = {fitSig.p_value.toFixed(2)})</span></>}
                  </div>
                </>
              ) : undefined}
              lanes={events.length && vargaFit.data && Math.abs(vargaFit.data.window_min * 60 - rectRange.seconds) < 1 ? (
                <VargaLanes fit={vargaFit.data} seconds={rectRange.seconds} step={rectRange.step} value={rectOffset}
                  onChange={setRectOffset} eventNames={eventNames} />
              ) : undefined} />
            <div className="charts-row">{charts}{styleSwitch}</div>
            <EventPanel rules={rules} events={events} loading={checks.loading || curve.loading}
              storedWith={savedId !== null ? savedName : null} saveError={eventSaveError}
              ruleSet={ruleSet} onRuleSet={setRuleSet}
              checks={events.length ? checks.data?.checks ?? null : null}
              helps={events.length ? curve.data?.helps_decide ?? null : null}
              onAdd={(e) => saveEvents([...events, e])}
              onRemove={(i) => saveEvents(events.filter((_, j) => j !== i))} />
            {events.length > 0 && <VargaEvidence fit={vargaFit.data} loading={vargaFit.loading} eventNames={eventNames} />}
            <IndicativePanel periods={indicative.data?.periods ?? null} loading={indicative.loading} ruleSet={ruleSet} />
          </div>
        )}
      </Tabs>
    </main>
    </>
  );
}
