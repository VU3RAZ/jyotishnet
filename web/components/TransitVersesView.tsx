// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { useRef, useState } from "react";
import { Birth, ClassicalWriting, TransitVerseMatch, TransitVerses, transitVerses } from "@/lib/api";
import { N, t } from "@/lib/i18n";
import { prettyDate } from "@/lib/time";
import { grahaName, signName, topicName } from "@/lib/vocab";
import { anchor, Written } from "./ClassicalView";

const READS = { favours: "supports", against: "obstructs", mixed: "mixed" } as const;
const READS_LABEL = { favours: N("favours the native"), against: N("against the native"), mixed: N("mixed") };
const WEIGHT: Record<string, string> = { "1": N("full"), "0.5": N("half"), "0.25": N("a quarter") };
const day = (iso: string) => prettyDate(`${iso}T12:00:00Z`);

function Acting({ m }: { m: TransitVerseMatch }) {
  const spans = m.active_spans.map(([a, b]) => t("{a} to {b}", { a: day(a), b: day(b) })).join(", ");
  const text = {
    now: m.active_spans.length === 1 && m.active_spans[0][0] === m.entered && m.active_spans[0][1] === m.leaves
      ? t("acts throughout the sign") : t("acting now ({spans})", { spans }),
    later: t("acts later in this sign ({spans})", { spans }),
    past: t("its acting part of the sign is past ({spans})", { spans }),
    never: t("does not reach its acting part of the sign during this stay"),
  }[m.acting];
  return <span className={`acting ${m.acting}`}>{text}</span>;
}

function Card({ m, names, technical, lit }: {
  m: TransitVerseMatch; names: Record<string, string>; technical: Set<string>; lit: boolean;
}) {
  return (
    <article id={anchor(m.card)} className={`classical-card${lit ? " focus" : ""}${m.acting === "past" || m.acting === "never" ? " dormant" : ""}`}>
      <header>
        <strong>{t("{planet} in house {n} from the Moon", { planet: grahaName(m.planet), n: m.house })}</strong>
        <span className="muted"> · {signName(m.sign)}{m.retrograde ? ` (${t("retrograde")})` : ""}
          {m.bindus !== null && <> · {t("{n} bindus", { n: m.bindus })}</>}</span>
        <span className="refs muted small"> · Phaladeepika {m.refs.kapoor} (Kapoor)</span>
      </header>
      <p className="muted small evidence">
        {t("In this sign {a} to {b}", { a: day(m.entered), b: day(m.leaves) })}; <Acting m={m} /> · {m.evidence.join("; ")}
      </p>
      <ul className="classical-results">
        {m.results.map((r, i) => (
          <li key={i} className={r.cancelled_by ? "cancelled" : ""}>
            <span className={`dir ${READS[r.reads]}`}>{t(READS_LABEL[r.reads])}</span>{" "}
            <span className="say">{r.say}</span>{" "}
            <span className="muted small">({r.topics.map((x) => topicName(x, names[x] ?? x)).join(", ")}
              {!r.cancelled_by && <>; {t("weight")} {t(WEIGHT[String(r.weight)] ?? String(r.weight))}</>})</span>
            {r.handling === "sensitive" && <span className="tag">{t("astrologer only")}</span>}
            {r.handling === "check_only" && <span className="tag">{t("check only, never predicted")}</span>}
            {r.handling === "show" && r.topics.some((x) => technical.has(x)) && <span className="tag">{t("technical topic: no text")}</span>}
            {r.cancelled_by && <span className="muted small"> {t("cancelled: {why}", { why: r.cancelled_by })}</span>}
          </li>
        ))}
      </ul>
      {m.notes && <p className="muted small">{m.notes}</p>}
      {m.verse && (
        <details className="verse">
          <summary>{t("Verse")}</summary>
          <p>{m.verse.translation}</p>
          {m.verse.notes && <p className="muted small">{t("Translator's note (not Mantreswara): {text}", { text: m.verse.notes })}</p>}
        </details>
      )}
    </article>
  );
}

export function TransitVersesView({ birth, transit, data, loading, astrologer, onAstrologer }: {
  birth: Birth; transit: Birth; data: TransitVerses | null; loading: boolean;
  astrologer: boolean; onAstrologer: (v: boolean) => void;
}) {
  const [writing, setWriting] = useState<(ClassicalWriting & { empty: boolean }) | null>(null);
  const [writeFor, setWriteFor] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const key = JSON.stringify([birth, transit.local_datetime.slice(0, 10)]);
  const technical = new Set(data?.technical_topics ?? []);

  async function write() {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true); setError(null); setWriting(null);
    try {
      setWriting(await transitVerses.write(birth, transit, ac.signal));
      setWriteFor(key);
    } catch (e) {
      if (!ac.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (abort.current === ac) setBusy(false);
    }
  }

  return (
    <section className="reading-view classical-view transit-verses" aria-labelledby="transit-verses-h">
      <h3 id="transit-verses-h">{t("Transit verses (Phaladeepika)")}</h3>
      <p className="view-lead">
        {t("What Mantreswara gives for each planet's transit through the houses counted from the natal Moon, with the chapter's rules applied: vedha, aspects, dignity, combustion, the planet's own Ashtakavarga bindus, and the part of the sign in which each planet acts (verse 25). The results are our short wording of the verses. Drafts awaiting expert review.")}
      </p>
      <label className="field inline check">
        <input type="checkbox" checked={astrologer} onChange={(e) => onAstrologer(e.target.checked)} />
        <span>{t("Astrologer's view: also results kept out of readings (sensitive, check only)")}</span>
      </label>

      <div className="reading-draft">
        <div className="classical-actions">
          <button type="button" onClick={write} disabled={busy || !data}>
            {writing ? t("Write again") : t("Write the transit reading")}
          </button>
          {busy && <><span className="muted"> {t("Writing… (about a minute)")}</span>
            <button type="button" className="quiet" onClick={() => { abort.current?.abort(); setBusy(false); }}>{t("Cancel")}</button></>}
        </div>
        <p className="muted small">
          {t("The reading leaves out the Moon (it changes sign every two or three days) and planets whose acting part of the sign is past or not reached.")}
        </p>
        {error && <p className="disclaimer">{t("The local model could not write the reading: {why}", { why: error })}</p>}
        {writing && (
          <>
            {writeFor !== key && <p className="disclaimer">{t("Written for another date; write again for this one.")}</p>}
            {writing.empty
              ? <p className="muted">{t("No transit result applies for a reading on this date.")}</p>
              : writing.check.problems.length === 0
                ? <p className="checks-ok small">{t("Checks passed: {n} sentences, each citing a verse that holds for this chart.", { n: writing.check.sentences })}</p>
                : (
                  <div className="disclaimer">
                    <p>{t("{n} problem(s) found by the checks; read with care:", { n: writing.check.problems.length })}</p>
                    <ul>{writing.check.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
                  </div>
                )}
            {!writing.empty && <Written text={writing.text} onCite={setLit} />}
          </>
        )}
      </div>

      {!data ? <p className="muted">{loading ? t("Checking the verses…") : t("No reading yet.")}</p> : (
        <>
          <div className="classical-cards">
            {data.matches.map((m) => <Card key={m.card} m={m} names={data.topic_names} technical={technical} lit={lit === m.card} />)}
          </div>
          {data.principles.map((p) => <p key={p.id} className="muted small">Phaladeepika {p.id.split(".").slice(1).join(".")}: {p.say}</p>)}
          <p className="source muted small">
            {data.source.text}, {data.source.section} · {data.status === "draft" ? t("draft") : data.status}
            {!data.corpus && <> · {t("The verse texts appear when the private corpus is on this computer.")}</>}
          </p>
        </>
      )}
    </section>
  );
}
