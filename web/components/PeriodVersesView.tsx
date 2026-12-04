// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { useRef, useState } from "react";
import { Birth, ClassicalWriting, PeriodVerses, periodVerses } from "@/lib/api";
import { t } from "@/lib/i18n";
import { prettyDate } from "@/lib/time";
import { grahaName } from "@/lib/vocab";
import { ClassicalCard, Written } from "./ClassicalView";

const day = (iso: string) => prettyDate(`${iso}T12:00:00Z`);

/** BPHS verses for the Vimshottari Mahadasha and Antardasha running on a date. */
export function PeriodVersesView({ birth, on, data, loading, astrologer, onAstrologer }: {
  birth: Birth; on: string; data: PeriodVerses | null; loading: boolean;
  astrologer: boolean; onAstrologer: (v: boolean) => void;
}) {
  const [writing, setWriting] = useState<(ClassicalWriting & { empty: boolean }) | null>(null);
  const [writeFor, setWriteFor] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const key = JSON.stringify([birth, on]);
  const technical = new Set(data?.technical_topics ?? []);
  const p = data?.periods;

  async function write() {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true); setError(null); setWriting(null);
    try {
      setWriting(await periodVerses.write(birth, on, ac.signal));
      setWriteFor(key);
    } catch (e) {
      if (!ac.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (abort.current === ac) setBusy(false);
    }
  }

  return (
    <section className="reading-view classical-view period-verses" aria-labelledby="period-verses-h">
      <h3 id="period-verses-h">{t("Period verses (BPHS)")}</h3>
      <p className="view-lead">
        {t("What Parashara gives for the running Vimshottari Mahadasha (chapter 47) and Antardasha (chapters 52-60), from each lord's placement at birth. The results are our short wording of the verses. Drafts awaiting expert review.")}
      </p>
      {p && (
        <p className="period-now">
          {t("Mahadasha of {md} ({a} to {b}), Antardasha of {ad} ({c} to {d})", {
            md: grahaName(p.md), a: day(p.md_from), b: day(p.md_to), ad: grahaName(p.ad), c: day(p.ad_from), d: day(p.ad_to) })}
        </p>
      )}
      <label className="field inline check">
        <input type="checkbox" checked={astrologer} onChange={(e) => onAstrologer(e.target.checked)} />
        <span>{t("Astrologer's view: also results kept out of readings (sensitive, check only)")}</span>
      </label>

      <div className="reading-draft">
        <div className="classical-actions">
          <button type="button" onClick={write} disabled={busy || !data}>
            {writing ? t("Write again") : t("Write the period reading")}
          </button>
          {busy && <><span className="muted"> {t("Writing… (about a minute)")}</span>
            <button type="button" className="quiet" onClick={() => { abort.current?.abort(); setBusy(false); }}>{t("Cancel")}</button></>}
        </div>
        {error && <p className="disclaimer">{t("The local model could not write the reading: {why}", { why: error })}</p>}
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
            Brihat Parashara Hora Shastra, {t("chapters 47 and 52-60")} · {data.status === "draft" ? t("draft") : data.status}
            {!data.corpus && <> · {t("The verse texts appear when the private corpus is on this computer.")}</>}
          </p>
        </>
      )}
    </section>
  );
}
