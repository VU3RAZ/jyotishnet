// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

// Which Lagna of each varga the life events support (engine: varga_fit.py). Within the
// birth-time window a varga's Lagna can take several signs; each event is judged from
// its governing varga (marriage D9, children D7, career D10, …) by whether the dasha
// lords running on its date lord or occupy the event's house counted from that Lagna.
// A check against random dates says whether the best sign means anything.

import { VargaFit } from "@/lib/api";
import { t } from "@/lib/i18n";
import { eventName, grahaName, signName, vargaName } from "@/lib/vocab";

const pct = (x: number) => `${Math.round(x * 100)}%`;
const mins = (m: number) => `${m > 0 ? "+" : m < 0 ? "−" : ""}${Math.abs(m).toFixed(m % 1 ? 1 : 0)}`;

export function VargaEvidence({ fit, loading, eventNames }: {
  fit: VargaFit | null; loading: boolean; eventNames: Record<string, string>;
}) {
  if (!fit) return <p className="muted">{loading ? t("Judging the varga Lagnas against the events…") : ""}</p>;
  const judged = fit.vargas.filter((v) => v.events > 0);
  const waiting = fit.vargas.filter((v) => v.events === 0 && v.judged.length > 0);
  const none = fit.vargas.filter((v) => v.judged.length === 0);
  const ev = (id: string) => eventNames[id] ?? eventName(id, id);
  return (
    <section className="varga-evidence" aria-busy={loading} aria-labelledby="varga-evidence-h">
      <h2 id="varga-evidence-h">{t("Varga Lagnas and the life events")}</h2>
      <p className="muted">
        {t("Within ±{w} min of the recorded time each varga's Lagna can fall in several signs. Each event is judged from its own varga (marriage D9, children D7, career D10, property D4, siblings D3, vehicles D16, spiritual D20, education D24, parents D12; every event in D1): the antardasha lord running on its date scores 1 if it lords or occupies the event's house counted from that Lagna, the mahadasha lord 0.5. These are the draft R1 links, not stated in BPHS.", { w: fit.window_min })}
      </p>
      <p className="muted">
        {t("A best sign is always found, so each varga is also scored on random dates for the same events. Only a fit that random dates seldom reach says something about the birth time; with several vargas checked at once, expect one weak fit by chance.")}
      </p>
      <div className="table-wrap">
        <table className="varga-evidence-table">
          <thead>
            <tr><th scope="col">{t("Varga")}</th><th scope="col">{t("Events judged")}</th>
              <th scope="col">{t("Lagna across the window: share of the window, mean event score")}</th>
              <th scope="col">{t("Against random dates")}</th></tr>
          </thead>
          <tbody>
            {judged.map((v) => {
              const sig = v.significance;
              return (
                <tr key={v.varga}>
                  <th scope="row">D{v.varga} <span className="muted">{vargaName(v.varga)}</span></th>
                  <td>{Array.from(new Set(v.options[0]?.events.map((e) => e.event) ?? [])).map(ev).join(", ")}
                    <span className="muted"> · {t("{n} event(s)", { n: v.events })}</span></td>
                  <td>
                    <ul className="lagna-options">
                      {v.options.map((o) => (
                        <li key={o.sign} className={[o.sign === v.best ? "best" : "", o.recorded ? "recorded" : ""].join(" ")}
                          title={[
                            t("Times (min from the recorded time): {spans}", { spans: o.spans.map(([a, b]) => a === b ? mins(a) : `${mins(a)} … ${mins(b)}`).join(", ") }),
                            ...o.events.map((e) => `${ev(e.event)} ${e.date}: ${e.mahadasha ? grahaName(e.mahadasha) : "–"}–${e.antardasha ? grahaName(e.antardasha) : "–"}, ${
                              e.antar_linked ? t("antardasha lord linked") : t("antardasha lord not linked")}${e.maha_linked ? `, ${t("mahadasha lord linked")}` : ""}`),
                          ].join("\n")}>
                          <strong>{signName(o.sign)}</strong> {pct(o.share)} · {o.score.toFixed(2)}/{v.max_score}
                          {o.recorded && <span className="muted"> ({t("recorded time")})</span>}
                        </li>
                      ))}
                    </ul>
                  </td>
                  <td className={`sig ${sig ? sig.verdict.replace(/ /g, "-") : ""}`}>
                    {!sig ? (v.options.length < 2 ? t("the Lagna does not change in the window") : "–")
                      : <>
                          {sig.verdict === "unlikely by chance" ? t("unlikely by chance") : sig.verdict === "weak" ? t("weak") : t("no signal")}
                          <span className="muted"> (p = {sig.p_value.toFixed(2)})</span>
                          {v.best === null && <div className="muted">{t("no single best sign")}</div>}
                        </>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {judged.length === 0 && <p className="muted">{t("None of the events is judged from a varga yet.")}</p>}
      {waiting.length > 0 && (
        <p className="muted small">
          {t("No event yet for {list}.", { list: waiting.map((v) => `D${v.varga} (${v.judged.map(ev).join(", ")})`).join("; ") })}
        </p>
      )}
      <p className="muted small">
        {t("{list}: no event type is judged from these, so only the stability badges apply.", { list: none.map((v) => `D${v.varga}`).join(", ") })}
      </p>
    </section>
  );
}
