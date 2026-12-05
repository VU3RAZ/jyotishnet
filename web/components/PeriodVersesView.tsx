// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { useRef, useState } from "react";
import { Birth, ClassicalWriting, PeriodDepth, PeriodVerses, periodVerses } from "@/lib/api";
import { N, t } from "@/lib/i18n";
import { prettyDate, prettyLocal } from "@/lib/time";
import { grahaName } from "@/lib/vocab";
import { ClassicalCard, ModelNote, Written } from "./ClassicalView";

const day = (iso: string) => prettyDate(`${iso}T12:00:00Z`);
const DEPTHS: { id: PeriodDepth; label: string }[] = [
  { id: 2, label: N("Antardasha") }, { id: 3, label: N("Pratyantardasha") },
  { id: 4, label: N("Sookshma dasha") }, { id: 5, label: N("Prana dasha") },
];

/** BPHS and Phaladeepika verses for the Vimshottari periods running on a date (or, for
 * Sookshma and Prana periods, at the ribbon's moment). */
export function PeriodVersesView({ birth, on, at, data, loading, depth, onDepth }: {
  birth: Birth; on: string; at?: string; data: PeriodVerses | null; loading: boolean;
  depth: PeriodDepth; onDepth: (d: PeriodDepth) => void;
}) {
  const [writing, setWriting] = useState<(ClassicalWriting & { empty: boolean }) | null>(null);
  const [writeFor, setWriteFor] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const key = JSON.stringify([birth, on, depth, at]);
  const technical = new Set(data?.technical_topics ?? []);
  const p = data?.periods;
  // "1915-01-09T10:09Z" (UT) -> date and time on the birth place's clock, as the ribbon shows
  const when = (iso: string) => prettyLocal(Date.parse(iso.replace("Z", ":00Z")) + birth.utc_offset_hours * 3600_000);

  async function write() {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true); setError(null); setWriting(null);
    try {
      setWriting(await periodVerses.write(birth, on, depth, at, ac.signal));
      setWriteFor(key);
    } catch (e) {
      if (!ac.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (abort.current === ac) setBusy(false);
    }
  }

  return (
    <section className="reading-view classical-view period-verses" aria-labelledby="period-verses-h">
      <h3 id="period-verses-h">{t("Period verses (BPHS, Phaladeepika)")}</h3>
      <p className="view-lead">
        {t("What Parashara (BPHS 47, 52-63) and Mantreswara (Phaladeepika 19-21) give for the running Vimshottari periods, from each lord's placement and lordship at birth. The results are our short wording of the verses. Drafts awaiting expert review.")}
      </p>
      <label className="period-depth">
        {t("Periods down to")}{" "}
        <select value={depth} onChange={(e) => onDepth(Number(e.target.value) as PeriodDepth)}>
          {DEPTHS.map((d) => <option key={d.id} value={d.id}>{t(d.label)}</option>)}
        </select>
      </label>
      {depth >= 4 && (
        <p className="muted small">
          {t("Sookshma and Prana periods last days or hours: they are read at the ribbon's moment, and one minute of birth time moves every dasa date by a few days, so they need a rectified birth time.")}
        </p>
      )}
      {p && (
        <p className="period-now">
          {t("Mahadasha of {md} ({a} to {b}), Antardasha of {ad} ({c} to {d})", {
            md: grahaName(p.md), a: day(p.md_from), b: day(p.md_to), ad: grahaName(p.ad), c: day(p.ad_from), d: day(p.ad_to) })}
          {p.pd && p.pd_from && p.pd_to && <>; {t("Pratyantardasha of {p} ({a} to {b})", { p: grahaName(p.pd), a: day(p.pd_from), b: day(p.pd_to) })}</>}
          {p.sd && p.sd_from && p.sd_to && <>; {t("Sookshma of {p} ({a} to {b})", { p: grahaName(p.sd), a: when(p.sd_from), b: when(p.sd_to) })}</>}
          {p.prd && p.prd_from && p.prd_to && <>; {t("Prana of {p} ({a} to {b})", { p: grahaName(p.prd), a: when(p.prd_from), b: when(p.prd_to) })}</>}
        </p>
      )}

      <div className="reading-draft">
        <div className="classical-actions">
          <button type="button" onClick={write} disabled={busy || !data}>
            {writing ? t("Write again") : t("Write the period reading")}
          </button>
          {busy && <><span className="muted"> {t("Writing… (about a minute)")}</span>
            <button type="button" className="quiet" onClick={() => { abort.current?.abort(); setBusy(false); }}>{t("Cancel")}</button></>}
        </div>
        <ModelNote llm={data?.llm} />
        {error && <p className="disclaimer">{t("The model could not write the reading: {why}", { why: error })}</p>}
        {writing && (
          <>
            {writeFor !== key && <p className="disclaimer">{t("Written for another date; write again for this one.")}</p>}
            {writing.empty
              ? <p className="muted">{t("No period result applies for a reading on this date.")}</p>
              : writing.check.problems.length === 0
                ? <p className="checks-ok small">{t("Checks passed: {n} sentences, each citing a verse that holds for this chart.", { n: writing.check.sentences })}</p>
                : (
                  <div className="disclaimer">
                    <p>{t("{n} problem(s) found by the checks; read with care:", { n: writing.check.problems.length })}</p>
                    <ul>{writing.check.problems.map((x, i) => <li key={i}>{x}</li>)}</ul>
                  </div>
                )}
            {!writing.empty && <Written text={writing.text} onCite={setLit} />}
          </>
        )}
      </div>

      {!data ? <p className="muted">{loading ? t("Checking the verses…") : t("No reading yet.")}</p> : (
        <>
          {data.matches.length === 0 && <p className="muted">{t("No period verse holds on this date.")}</p>}
          <div className="classical-cards">
            {data.matches.map((m) => <ClassicalCard key={m.card} m={m} technical={technical} names={data.topic_names} lit={lit === m.card} />)}
          </div>
          <p className="source muted small">
            {t("Brihat Parashara Hora Shastra 47, 52-63; Phaladeepika 19-21")} · {data.status === "draft" ? t("draft") : data.status}
            {!data.corpus && <> · {t("The verse texts appear when the private corpus is on this computer.")}</>}
          </p>
        </>
      )}
    </section>
  );
}
