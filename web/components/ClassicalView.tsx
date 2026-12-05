// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { Fragment, ReactNode, useRef, useState } from "react";
import { Birth, Classical, classical, ClassicalMatch, ClassicalResult, ClassicalWriting, LlmInfo } from "@/lib/api";
import { N, t } from "@/lib/i18n";
import { openModelSettings, useLiveLlm } from "./ModelSettings";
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

/** Which model writes, and, for one on another company's server, what is sent there. */
export function ModelNote({ llm: given }: { llm?: LlmInfo }) {
  const live = useLiveLlm();
  const llm = live ?? given;
  if (!llm) return null;
  const who = llm.model ? t("{model} at {host}", { model: llm.model, host: llm.host }) : llm.host;
  return (
    <p className="muted small model-note">
      {llm.local ? t("Written by {who}, on this computer or your own network.", { who })
        : t("Written by {who}. The results and verse numbers are sent there; the name and birth details are not.", { who })}
      {" "}<button type="button" className="link-button" onClick={openModelSettings}>{t("Change the model")}</button>
    </p>
  );
}

const BOOK: Record<string, string> = { bphs: "BPHS", pd: "PD" };
/** "bphs.24.13" -> "BPHS 24.13" */
export const citeLabel = (card: string) => `${BOOK[card.split(".")[0]] ?? card.split(".")[0]} ${verseNo(card)}`;
const FRACTION: Record<string, string> = { "0.5": "½", "0.25": "¼" };

/** Another result of a cited verse that reads the opposite way (favours against against). */
type Tension = { card: string; say: string; reads: ClassicalResult["reads"]; topics: string[] };
type Line = { say: string; reads: ClassicalResult["reads"]; handling: ClassicalResult["handling"];
  cites: { card: string; weight: number }[];
  /** The other topics this result also counts for. */
  also: string[]; tensions: Tension[] };
const lineKey = (reads: string, say: string) => `${reads}|${say.trim().toLowerCase()}`;
const OPPOSITE: Record<string, string> = { favours: "against", against: "favours" };
type Topic = { id: string; lines: Line[]; n: number; favours: number; against: number; cards: string[] };

/** The results that hold, by topic; results with the same wording and reading share one line with all their verses. */
export function byTopic(matches: ClassicalMatch[], technical: Set<string>): Topic[] {
  const topics = new Map<string, Topic>();
  for (const m of matches) {
    for (const r of m.results) {
      if (r.cancelled_by) continue;
      for (const x of r.topics) {
        if (technical.has(x)) continue;
        const tp = topics.get(x) ?? { id: x, lines: [], n: 0, favours: 0, against: 0, cards: [] };
        topics.set(x, tp);
        tp.n += 1;
        if (r.reads === "favours") tp.favours += 1;
        if (r.reads === "against") tp.against += 1;
        if (!tp.cards.includes(m.card)) tp.cards.push(m.card);
        const key = lineKey(r.reads, r.say);
        let line = tp.lines.find((l) => lineKey(l.reads, l.say) === key);
        if (!line) { line = { say: r.say, reads: r.reads, handling: r.handling, cites: [], also: [], tensions: [] }; tp.lines.push(line); }
        if (r.handling !== "show") line.handling = r.handling;
        if (!line.cites.some((c) => c.card === m.card)) line.cites.push({ card: m.card, weight: r.weight });
        for (const y of r.topics) if (y !== x && !technical.has(y) && !line.also.includes(y)) line.also.push(y);
        for (const r2 of m.results) {
          if (r2 === r || r2.cancelled_by || OPPOSITE[r.reads] !== r2.reads) continue;
          if (line.tensions.some((u) => u.card === m.card && u.say === r2.say)) continue;
          line.tensions.push({ card: m.card, say: r2.say, reads: r2.reads, topics: r2.topics.filter((y) => !technical.has(y)) });
        }
      }
    }
  }
  // Lines cited by more verses first, then at full strength first.
  const score = (l: Line) => l.cites.reduce((a, c) => a + c.weight, 0);
  for (const tp of topics.values()) tp.lines.sort((a, b) => score(b) - score(a));
  return Array.from(topics.values()).sort((a, b) => b.n - a.n);
}

const GROUPS: { reads: ClassicalResult["reads"]; label: string }[] = [
  { reads: "favours", label: N("Favours the native") }, { reads: "against", label: N("Against the native") },
  { reads: "mixed", label: N("Mixed") },
];

export function ClassicalView({ birth, data, loading }: { birth: Birth; data: Classical | null; loading: boolean }) {
  const [writing, setWriting] = useState<(ClassicalWriting & { empty: boolean }) | null>(null);
  const [writeFor, setWriteFor] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const [pick, setPick] = useState<string>("");
  const [showCards, setShowCards] = useState(false);
  const [hl, setHl] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const technical = new Set(data?.technical_topics ?? []);
  const topics = data ? byTopic(data.matches, technical) : [];
  const cur = topics.find((x) => x.id === pick) ?? topics[0] ?? null;
  const topic = cur?.id ?? "";
  const writeKey = JSON.stringify([birth, topic]);
  const names = data?.topic_names ?? {};
  const tname = (x: string) => topicName(x, names[x] ?? x);

  async function write() {
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    setBusy(true); setError(null); setWriting(null);
    try {
      setWriting(await classical.write(birth, topic || null, ac.signal));
      setWriteFor(writeKey);
    } catch (e) {
      if (!ac.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (abort.current === ac) setBusy(false);
    }
  }
  function cite(card: string) {
    setShowCards(true); setLit(card);
    requestAnimationFrame(() => document.getElementById(anchor(card))?.scrollIntoView({ block: "center", behavior: "smooth" }));
  }
  /** Open another topic with the same result lit up there. */
  function goTo(x: string, key: string | null) {
    setPick(x); setShowCards(false); setHl(key);
    requestAnimationFrame(() => document.querySelector(".topic-lines li.focus, .topic-head")?.scrollIntoView({ block: "center", behavior: "smooth" }));
  }
  const books = Array.from(new Set((data?.matches ?? []).map((m) => m.book.split(" ")[0])));

  return (
    <div className="reading-view classical-view topic-reading">
      {!data ? <p className="muted">{loading ? t("Checking the verses…") : t("No reading yet.")}</p> : (
        <div className="topic-layout">
          <nav className="topic-list" aria-label={t("Topics")}>
            <p className="muted small">{t("{n} results from {m} verses that hold", { n: topics.reduce((a, x) => a + x.n, 0), m: data.matches.length })}</p>
            {topics.map((x) => (
              <button key={x.id} type="button" aria-pressed={x.id === topic} onClick={() => { setPick(x.id); setShowCards(false); setHl(null); }}>
                <span className="topic-name">{tname(x.id)}</span>
                <span className="topic-bar" aria-hidden="true">
                  <span className="fav" style={{ width: `${(100 * x.favours) / x.n}%` }} />
                  <span className="ag" style={{ width: `${(100 * x.against) / x.n}%` }} />
                </span>
                <span className="count">{x.n}</span>
              </button>
            ))}
          </nav>

          {cur && (
            <section className="topic-body" aria-labelledby="topic-h">
              <header className="topic-head">
                <h3 id="topic-h">{tname(cur.id)}</h3>
                <span className="muted small">
                  {t("{n} results: {f} favour, {a} against · {v} verses", { n: cur.n, f: cur.favours, a: cur.against, v: cur.cards.length })}
                </span>
              </header>
              {GROUPS.map((g) => {
                const lines = cur.lines.filter((l) => l.reads === g.reads);
                if (!lines.length) return null;
                return (
                  <div key={g.reads} className={`topic-group ${READS[g.reads]}`}>
                    <h4>{t(g.label)} <span className="count">{lines.length}</span></h4>
                    <ul className="topic-lines">
                      {lines.map((l, i) => (
                        <li key={i} className={hl === lineKey(l.reads, l.say) ? "focus" : undefined}>
                          <span className="say">{l.say}</span>
                          {l.handling === "sensitive" && <span className="tag">{t("astrologer only")}</span>}
                          {l.handling === "check_only" && <span className="tag">{t("check only, never predicted")}</span>}
                          <span className="cites">
                            {l.cites.map((c) => (
                              <a key={c.card} className="cite" href={`#${anchor(c.card)}`} onClick={(e) => { e.preventDefault(); cite(c.card); }}
                                title={c.weight < 1 ? t("at {w} strength (verses 145-148)", { w: FRACTION[String(c.weight)] ?? String(c.weight) }) : undefined}>
                                {citeLabel(c.card)}{c.weight < 1 ? ` ${FRACTION[String(c.weight)] ?? ""}` : ""}
                              </a>
                            ))}
                          </span>
                          {l.also.length > 0 && (
                            <span className="also">
                              {t("also in")}{" "}
                              {l.also.map((y, j) => (
                                <Fragment key={y}>{j > 0 && ", "}
                                  <button type="button" className="link-button" onClick={() => goTo(y, lineKey(l.reads, l.say))}>{tname(y)}</button>
                                </Fragment>
                              ))}
                            </span>
                          )}
                          {l.tensions.map((u) => (
                            <span key={u.card + u.say} className={`tension ${READS[u.reads]}`}>
                              {u.reads === "against"
                                ? t("{card} also reads against the native: {say}", { card: citeLabel(u.card), say: u.say })
                                : t("{card} also reads in favour of the native: {say}", { card: citeLabel(u.card), say: u.say })}
                              {u.topics.length > 0 && <> ({u.topics.map((y, j) => (
                                <Fragment key={y}>{j > 0 && ", "}
                                  <button type="button" className="link-button" onClick={() => goTo(y, lineKey(u.reads, u.say))}>{tname(y)}</button>
                                </Fragment>
                              ))})</>}
                            </span>
                          ))}
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}

              <div className="reading-draft">
                <div className="classical-actions">
                  <button type="button" onClick={write} disabled={busy}>
                    {writing ? t("Write again") : t("Write this topic as prose")}
                  </button>
                  {busy && <><span className="muted"> {t("Writing… (about a minute)")}</span>
                    <button type="button" className="quiet" onClick={() => { abort.current?.abort(); setBusy(false); }}>{t("Cancel")}</button></>}
                </div>
                <ModelNote llm={data.llm} />
                {error && <p className="disclaimer">{t("The model could not write the reading: {why}", { why: error })}</p>}
                {writing && (
                  <>
                    {writeFor !== writeKey && <p className="disclaimer">{t("Written for another topic or birth time; write again for this one.")}</p>}
                    {writing.empty ? <p className="muted">{t("No result for this topic.")}</p> : writing.check.problems.length === 0
                      ? <p className="checks-ok small">{t("Checks passed: {n} sentences, each citing a verse that holds for this chart.", { n: writing.check.sentences })}</p>
                      : (
                        <div className="disclaimer">
                          <p>{t("{n} problem(s) found by the checks; read with care:", { n: writing.check.problems.length })}</p>
                          <ul>{writing.check.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
                        </div>
                      )}
                    {!writing.empty && <Written text={writing.text} onCite={cite} />}
                    <p className="source muted small">
                      {t("Model: {model}, {s} s", { model: (writing.meta.model ?? "").split("/").pop() ?? "", s: writing.meta.seconds })}
                    </p>
                  </>
                )}
              </div>

              <details className="topic-cards" open={showCards} onToggle={(e) => setShowCards((e.target as HTMLDetailsElement).open)}>
                <summary>{t("The verses behind these lines ({n})", { n: cur.cards.length })}</summary>
                <div className="classical-cards">
                  {data.matches.filter((m) => cur.cards.includes(m.card)).map((m) =>
                    <ClassicalCard key={m.card} m={m} technical={technical} names={names} lit={lit === m.card} />)}
                </div>
              </details>
            </section>
          )}
          {!cur && <p className="muted">{t("No verse holds for this chart.")}</p>}
        </div>
      )}
      {data && (
        <details className="about-note">
          <summary>{t("About these lines")}</summary>
          <p>{t("The engine checks each verse's condition against this chart; each line is our short wording of the verses cited, weighed by the lord's strength (BPHS 24.145-148: ½ and ¼ mark reduced strength). Drafts awaiting expert review.")}</p>
          {data.principles.map((p) => <p key={p.id} className="muted small">BPHS {verseNo(p.id)}: {p.say}</p>)}
          <p className="source muted small">
            {books.join(", ")} · {data.status === "draft" ? t("draft") : data.status}
            {!data.corpus && <> · {t("The verse texts appear when the private corpus is on this computer.")}</>}
          </p>
        </details>
      )}
    </div>
  );
}
