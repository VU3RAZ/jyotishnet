// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { Fragment, ReactNode, useRef, useState } from "react";
import { Birth, Classical, classical, ClassicalMatch, ClassicalResult, ClassicalWriting } from "@/lib/api";
import { N, t } from "@/lib/i18n";
import { grahaName, topicName } from "@/lib/vocab";

const READS = { favours: "supports", against: "obstructs", mixed: "mixed" } as const;
const READS_LABEL = { favours: N("favours the native"), against: N("against the native"), mixed: N("mixed") };
const STRENGTH = { full: N("full strength"), middling: N("half strength"), little: N("a quarter of its strength") };
const EDITION: Record<string, string> = { santhanam: "Santhanam", jha: "Jha", kapoor: "Kapoor" };
export const anchor = (card: string) => `card-${card.replace(/\./g, "-")}`;
export const verseNo = (card: string) => card.split(".").slice(1).join(".");   // "bphs.24.10" -> "24.10"

/** The model's text: "## Heading" lines and paragraphs; [bphs.24.10, pd.26.Sa.3, ...] become links to the cards. */
export function Written({ text, onCite }: { text: string; onCite: (card: string) => void }) {
  const cite = (s: string): ReactNode[] => s.split(/(\[(?:bphs|pd)\.[\w.,\s]+\])/g).map((part, i) => {
    const m = part.match(/^\[(.*)\]$/);
    if (!m) return <Fragment key={i}>{part}</Fragment>;
    return <Fragment key={i}>{" "}{m[1].split(",").map((id) => id.trim()).map((id) => (
      <a key={id} className="cite" href={`#${anchor(id)}`} onClick={() => onCite(id)}>[{verseNo(id)}]</a>
    ))}</Fragment>;
  });
  return (
    <div className="classical-written">
      {text.split("\n").filter((l) => l.trim()).map((l, i) =>
        l.startsWith("#") ? <h4 key={i}>{l.replace(/^#+\s*/, "")}</h4> : <p key={i}>{cite(l)}</p>)}
    </div>
  );
}

function ResultRow({ r, technical, names }: { r: ClassicalResult; technical: Set<string>; names: Record<string, string> }) {
  const tech = r.topics.some((x) => technical.has(x));
  return (
    <li className={r.cancelled_by ? "cancelled" : ""}>
      <span className={`dir ${READS[r.reads]}`}>{t(READS_LABEL[r.reads])}</span>{" "}
      <span className="say">{r.say}</span>{" "}
      <span className="muted small">({r.topics.map((x) => (x === "longevity" ? t("longevity") : topicName(x, names[x] ?? x))).join(", ")})</span>
      {r.handling === "sensitive" && <span className="tag">{t("astrologer only")}</span>}
      {r.handling === "check_only" && <span className="tag">{t("check only, never predicted")}</span>}
      {tech && r.handling === "show" && <span className="tag">{t("technical topic: no text")}</span>}
      {r.cancelled_by && (
        <span className="muted small"> {t("cancelled by {card}: opposite reading from the same planet's other house (verse 146)", { card: verseNo(r.cancelled_by) })}</span>
      )}
    </li>
  );
}

export function ClassicalCard({ m, technical, names, lit }: { m: ClassicalMatch; technical: Set<string>; names: Record<string, string>; lit: boolean }) {
  return (
    <article id={anchor(m.card)} className={`classical-card${lit ? " focus" : ""}`}>
      <header>
        <strong>{m.lord && m.lord_of && m.in_house
          ? t("Lord of house {h} ({lord}) in house {n}", { h: m.lord_of, lord: grahaName(m.lord), n: m.in_house })
          : m.title}</strong>
        {m.strength && <span className="muted"> · {t(STRENGTH[m.strength])}</span>}
        <span className="refs muted small">
          {" "}· {m.book.split(" ")[0]} {Object.entries(m.refs).map(([ed, r]) => `${r} (${EDITION[ed] ?? ed})`).join(", ")}
        </span>
      </header>
      <p className="muted small evidence">{m.evidence.join("; ")}</p>
      {m.results.length === 0
        ? <p className="muted small">{t("No result of this verse applies: its conditions do not hold.")}</p>
        : <ul className="classical-results">{m.results.map((r, i) => <ResultRow key={i} r={r} technical={technical} names={names} />)}</ul>}
      {m.notes && <p className="muted small">{m.notes}</p>}
      {m.verse && (
        <details className="verse">
          <summary>{t("Verse")}</summary>
          {m.verse.sanskrit && <p lang="sa" className="sanskrit">{m.verse.sanskrit}</p>}
          <p>{m.verse.translation}</p>
          {m.verse.notes && <p className="muted small">{t("Translator's note (not Parashara): {text}", { text: m.verse.notes })}</p>}
        </details>
      )}
    </article>
  );
}

export function ClassicalView({ birth, data, loading, astrologer, onAstrologer }: {
  birth: Birth; data: Classical | null; loading: boolean;
  astrologer: boolean; onAstrologer: (v: boolean) => void;
}) {
  const [writing, setWriting] = useState<(ClassicalWriting & { empty: boolean }) | null>(null);
  const [writeFor, setWriteFor] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const [topic, setTopic] = useState<string>("");
  const abort = useRef<AbortController | null>(null);
  const birthKey = JSON.stringify([birth, topic]);
  const technical = new Set(data?.technical_topics ?? []);

  async function write() {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true); setError(null); setWriting(null);
    try {
      setWriting(await classical.write(birth, topic || null, ac.signal));
      setWriteFor(birthKey);
    } catch (e) {
      if (!ac.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (abort.current === ac) setBusy(false);
    }
  }
  function cancel() { abort.current?.abort(); setBusy(false); }

  const cards = data?.matches ?? [];
  const books = Array.from(new Set(cards.map((m) => m.book)));
  const topicsUsed = Array.from(new Set((data?.used ?? []).flatMap((u) => u.topics)));
  const stale = writing && writeFor !== birthKey;

  return (
    <div className="reading-view classical-view">
      <p className="view-lead">
        {t("Verses of BPHS (effects of the house lords) whose conditions hold for this chart. The engine checks each verse; the results are our short wording of it, weighed by the lord's strength (verses 145-148). Drafts awaiting expert review.")}
      </p>
      <label className="field inline check">
        <input type="checkbox" checked={astrologer} onChange={(e) => onAstrologer(e.target.checked)} />
        <span>{t("Astrologer's view: also results kept out of readings (sensitive, check only)")}</span>
      </label>

      <section className="reading-draft" aria-labelledby="classical-written-h">
        <h3 id="classical-written-h">{t("Reading written by the local model")}</h3>
        <p className="muted small">
          {t("The model sees only the results a reading may use and must cite a verse in every sentence; the checks below are the engine's. It takes about a minute.")}
        </p>
        <div className="classical-actions">
          <label className="field inline">
            <span>{t("Topic")}</span>
            <select value={topic} onChange={(e) => setTopic(e.target.value)}>
              <option value="">{t("All topics")}</option>
              {topicsUsed.map((x) => <option key={x} value={x}>{topicName(x, data?.topic_names[x] ?? x)}</option>)}
            </select>
          </label>
          <button type="button" onClick={write} disabled={busy || !data}>
            {writing ? t("Write again") : t("Write the reading")}
          </button>
          {busy && <><span className="muted"> {t("Writing… (about a minute)")}</span>
            <button type="button" className="quiet" onClick={cancel}>{t("Cancel")}</button></>}
        </div>
        {error && <p className="disclaimer">{t("The local model could not write the reading: {why}", { why: error })}</p>}
        {writing && (
          <>
            {stale && <p className="disclaimer">{t("Written for an earlier birth time; write again for this one.")}</p>}
            {writing.empty ? <p className="muted">{t("No result for this topic.")}</p> : writing.check.problems.length === 0
              ? <p className="checks-ok small">{t("Checks passed: {n} sentences, each citing a verse that holds for this chart.", { n: writing.check.sentences })}</p>
              : (
                <div className="disclaimer">
                  <p>{t("{n} problem(s) found by the checks; read with care:", { n: writing.check.problems.length })}</p>
                  <ul>{writing.check.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
                </div>
              )}
            {!writing.empty && <Written text={writing.text} onCite={setLit} />}
            <p className="source muted small">
              {t("Model: {model}, {s} s", { model: (writing.meta.model ?? "").split("/").pop() ?? "", s: writing.meta.seconds })}
            </p>
          </>
        )}
      </section>

      <section aria-labelledby="classical-cards-h">
        <h3 id="classical-cards-h">{t("Verses that hold ({n})", { n: cards.length })}</h3>
        {!data ? <p className="muted">{loading ? t("Checking the verses…") : t("No reading yet.")}</p> : (
          <div className="classical-cards">
            {books.map((b, i) => (
              <details key={b} className="classical-book" open={i === 0 || books.length <= 3}>
                <summary>{b} <span className="muted small">({cards.filter((m) => m.book === b).length})</span></summary>
                {cards.filter((m) => m.book === b).map((m) =>
                  <ClassicalCard key={m.card} m={m} technical={technical} names={data.topic_names} lit={lit === m.card} />)}
              </details>
            ))}
          </div>
        )}
        {data && (
          <>
            {data.principles.map((p) => <p key={p.id} className="muted small">BPHS {verseNo(p.id)}: {p.say}</p>)}
            <p className="source muted small">
              {data.source.text}, {data.source.section} · {data.status === "draft" ? t("draft") : data.status}
              {!data.corpus && <> · {t("The verse texts appear when the private corpus is on this computer.")}</>}
            </p>
          </>
        )}
      </section>
    </div>
  );
}
