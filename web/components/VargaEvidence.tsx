// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

// Which Lagna of each varga the life events support (engine: varga_fit.py), as one
// table: a row per varga (D1 … D60), a column per sign (Aries … Pisces). A cell holds
// the share of the birth-time window in which that varga's Lagna falls in the sign and
// the mean score of the events judged from that varga; empty where the Lagna never
// falls there. The events column names what is judged from the varga and what is
// missing; the last column is the check against random event dates.

import { VargaFit, VargaOption } from "@/lib/api";
import { t } from "@/lib/i18n";
import { eventName, grahaName, signName, signShort, vargaName } from "@/lib/vocab";

const SIGNS = Array.from({ length: 12 }, (_, i) => i);
const pct = (x: number) => `${Math.round(x * 100)}%`;
const mins = (m: number) => `${m > 0 ? "+" : m < 0 ? "−" : ""}${Math.abs(m).toFixed(m % 1 ? 1 : 0)}`;

function tip(o: VargaOption, ev: (id: string) => string): string {
  return [
    t("Times (min from the recorded time): {spans}", {
      spans: o.spans.map(([a, b]) => (a === b ? mins(a) : `${mins(a)} … ${mins(b)}`)).join(", ") }),
    ...o.events.map((e) => `${ev(e.event)} ${e.date}: ${e.mahadasha ? grahaName(e.mahadasha) : "–"}–${
      e.antardasha ? grahaName(e.antardasha) : "–"}, ${e.antar_linked ? t("antardasha lord linked") : t("antardasha lord not linked")}${
      e.maha_linked ? `, ${t("mahadasha lord linked")}` : ""}`),
  ].join("\n");
}

function VargaTable({ fit, eventNames }: { fit: VargaFit; eventNames: Record<string, string> }) {
  const ev = (id: string) => eventNames[id] ?? eventName(id, id);


  return (
    <>
      <ul className="varga-legend">
        <li><span className="share">24%</span> {t("Upper number, e.g. 24%: the share of the ±{w} min window in which this varga's Lagna is in this sign. From the birth time alone, the chance that this is the right Lagna.", { w: fit.window_min })}</li>
        <li><span className="score">1.00/1.5</span> {t("Lower number, e.g. 1.00/1.5: how well the events judged from this varga fit with the Lagna in this sign (mean score), out of the most possible: 1.5 for each event (antardasha lord linked 1, mahadasha lord 0.5).")}</li>
        <li><span className="legend-cell recorded">Li</span> {t("Framed cell: the sign at the recorded birth time.")}</li>
        <li><span className="score best">1.50/1.5</span> {t("Red underlined score: the best fit in the row. Hover a cell for its times and the dasha lords on each event date.")}</li>
      </ul>
      <div className="table-wrap">
        <table className="varga-evidence-table">
          <thead>
            <tr>
              <th scope="col">{t("Varga")} <span className="muted">· {t("Against random dates")}</span></th>
              {SIGNS.map((s) => <th key={s} scope="col" className="sign-col" title={signName(s)}>{signShort(s)}</th>)}
              <th scope="col">{t("Events judged")}</th>
            </tr>
          </thead>
          <tbody>
            {fit.vargas.map((v) => {
              const bySign = new Map(v.options.map((o) => [o.sign, o]));
              const entered = Array.from(new Set(v.options[0]?.events.map((e) => e.event) ?? []));
              const missing = v.judged.filter((id) => !entered.includes(id));
              const sig = v.significance;
              return (
                <tr key={v.varga} className={v.events ? "" : "no-events"}>
                  <th scope="row">
                    D{v.varga} <span className="muted">{vargaName(v.varga)}</span>
                    {v.events > 0 && (
                      <div className={`sig ${sig ? sig.verdict.replace(/ /g, "-") : ""}`}>
                        {!sig ? (v.options.length < 2 ? t("the Lagna does not change in the window") : "–")
                          : <>
                              {sig.verdict === "unlikely by chance" ? t("unlikely by chance") : sig.verdict === "weak" ? t("weak") : t("no signal")}
                              <span className="muted"> (p = {sig.p_value.toFixed(2)})</span>
                              {v.best === null && <span className="muted">, {t("no single best sign")}</span>}
                            </>}
                      </div>
                    )}
                  </th>
                  {SIGNS.map((s) => {
                    const o = bySign.get(s);
                    if (!o) return <td key={s} className="sign-cell empty" />;
                    return (
                      <td key={s} title={tip(o, ev)}
                        className={["sign-cell", o.sign === v.best ? "best" : "", o.recorded ? "recorded" : ""].join(" ")}>
                        <span className="share">{pct(o.share)}</span>
                        {v.events > 0 && <span className="score">{o.score.toFixed(2)}/{v.max_score}</span>}
                      </td>
                    );
                  })}
                  <td className="judged">
                    {v.judged.length === 0
                      ? <span className="muted">{t("No event type is judged from this varga")}</span>
                      : <>
                          {entered.length > 0 && <div>{entered.map(ev).join(", ")}</div>}
                          {missing.length > 0 && (
                            <div className="missing">{t("Missing: {list}", { list: missing.map(ev).join(", ") })}</div>
                          )}
                        </>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

// ---- the timeline ----------------------------------------------------------------

/** A varga's Lagna along the window: contiguous runs of one sign, with their mean score. */
function runs(v: VargaFit["vargas"][number], offs: number[]) {
  const out: { sign: number; from: number; to: number; score: number; option: VargaOption | undefined }[] = [];
  let start = 0;
  for (let i = 1; i <= v.signs.length; i++) {
    if (i === v.signs.length || v.signs[i] !== v.signs[start]) {
      const sc = v.scores.slice(start, i);
      out.push({ sign: v.signs[start], from: offs[start], to: offs[i - 1],
        score: sc.reduce((a, b) => a + b, 0) / sc.length, option: v.options.find((o) => o.sign === v.signs[start]) });
      start = i;
    }
  }
  return out;
}

/** The varga rows inside the time ribbon: one lane per varga, split where its Lagna
 *  changes sign, shaded by the event fit, on the ribbon's own time scale. One cursor (the
 *  ribbon's time) runs across them; click or drag on any lane to move it. */
export function VargaLanes({ fit, seconds, step, value, onChange, eventNames }: {
  fit: VargaFit; seconds: number; step: number; value: number;
  onChange: (sec: number) => void; eventNames: Record<string, string>;
}) {
  const ev = (id: string) => eventNames[id] ?? eventName(id, id);
  const offs = fit.offsets_min;
  const half = offs.length > 1 ? (offs[1] - offs[0]) / 2 : 0;
  const x = (m: number) => ((Math.max(-seconds, Math.min(seconds, m * 60)) + seconds) / (2 * seconds)) * 100;
  const cursor = ((value + seconds) / (2 * seconds)) * 100;
  const pick = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const f = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    onChange(Math.max(-seconds, Math.min(seconds, Math.round((f * 2 - 1) * seconds / step) * step)));
  };
  return (
    <details className="ribbon-lanes" open>
      <summary>{t("Varga Lagnas and the life events (D1 to D60)")}</summary>
      <div className="lanes" role="group" aria-label={t("Varga Lagnas along the birth-time window")}>
        {fit.vargas.map((v) => {
          const entered = Array.from(new Set(v.options[0]?.events.map((e) => e.event) ?? []));
          const missing = v.judged.filter((id) => !entered.includes(id));
          const sig = v.significance;
          return (
            <div key={v.varga} className={`lane${v.events ? "" : " no-events"}`} data-varga={v.varga}>
              <div className="lane-label">
                <strong>D{v.varga}</strong> <span className="muted">{vargaName(v.varga)}</span>
                <div className="lane-sub">
                  {v.judged.length === 0 ? t("No event type is judged from this varga")
                    : <>
                        {entered.length > 0 && <span>{entered.map(ev).join(", ")}</span>}
                        {entered.length > 0 && sig && (
                          <span className={`sig ${sig.verdict.replace(/ /g, "-")}`}> · {
                            sig.verdict === "unlikely by chance" ? t("unlikely by chance") : sig.verdict === "weak" ? t("weak") : t("no signal")
                          } (p = {sig.p_value.toFixed(2)})</span>
                        )}
                        {missing.length > 0 && (
                          <span className="missing" title={missing.map(ev).join("\n")}>{entered.length ? " · " : ""}{missing.length > 2
                            ? t("Missing: {n} event types (hover for the list)", { n: missing.length })
                            : t("Missing: {list}", { list: missing.map(ev).join(", ") })}</span>
                        )}
                      </>}
                </div>
              </div>
              <div className="lane-track" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); pick(e); }}
                onPointerMove={(e) => { if (e.buttons & 1) pick(e); }}>
                {runs(v, offs).map((r, k) => {
                  const left = x(r.from - half), right = x(r.to + half);
                  const f = v.events ? r.score / v.max_score : 0;
                  const wide = right - left;
                  return (
                    <span key={k}
                      className={["lane-seg", v.events ? "" : k % 2 ? "alt" : "", r.sign === v.best && v.events ? "best" : ""].join(" ")}
                      style={{ left: `${left}%`, width: `${wide}%`,
                        ...(v.events && f > 0 ? { background: `color-mix(in srgb, #6cc49a ${Math.round(f * 80)}%, var(--night))` } : {}) }}
                      title={[`${signName(r.sign)}: ${mins(r.from)} … ${mins(r.to)} ${t("min")}`,
                        ...(v.events ? [`${t("event score")} ${r.score.toFixed(2)}/${v.max_score}`] : []),
                        ...(r.option ? [tip(r.option, ev)] : [])].join("\n")}>
                      {wide > 2.6 && <span className="vt-sign">{signShort(r.sign)}</span>}
                      {v.events > 0 && wide > 6 && <span className="vt-score">{r.score.toFixed(1)}</span>}
                    </span>
                  );
                })}
                <span className="lane-zero" style={{ left: "50%" }} />
                <span className="lane-cursor" style={{ left: `${cursor}%` }} />
              </div>
            </div>
          );
        })}
      </div>
    </details>
  );
}

/** Below the ribbon: what the varga lanes mean, and the same evidence as a table. */
export function VargaEvidence({ fit, loading, eventNames }: {
  fit: VargaFit | null; loading: boolean; eventNames: Record<string, string>;
}) {
  if (!fit) return <p className="muted">{loading ? t("Judging the varga Lagnas against the events…") : ""}</p>;
  const w = fit.window_min;
  return (
    <section className="varga-evidence" aria-busy={loading} aria-labelledby="varga-evidence-h">
      <h2 id="varga-evidence-h">{t("Varga Lagnas and the life events")}</h2>
      <p className="muted">
        {t("Within ±{w} min of the recorded time each varga's Lagna can fall in several signs. Each event is judged from its own varga (marriage D9, children D7, career D10, property D4, siblings D3, vehicles D16, spiritual D20, education D24, parents D12; every event in D1): the antardasha lord running on its date scores 1 if it lords or occupies the event's house counted from that Lagna, the mahadasha lord 0.5. These are the draft R1 links, not stated in BPHS.", { w })}
      </p>
      <ul className="varga-legend">
        <li><span className="legend-swatch" style={{ background: "color-mix(in srgb, #6cc49a 60%, var(--night))" }} />
          {t("The varga rows are in the time panel at the top, under the life-event fit, on the same time scale. Each row is split where that varga's Lagna changes sign; the sign is written in each part. The greener, the better the events judged from that varga fit while its Lagna is in that sign.")}</li>
        <li><span className="legend-swatch best" />{t("Red frame: the best fit in the row.")}</li>
        <li><span className="legend-swatch cursor" />{t("Gold line: the time shown in the charts. Drag the slider, or click or drag on any row, to move it. The rows are a separate check from the life-event fit above them; they do not add up to it.")}</li>
      </ul>
      <details className="varga-table">
        <summary>{t("The same as a table (vargas by sign)")}</summary>
        <VargaTable fit={fit} eventNames={eventNames} />
      </details>
      <p className="muted small">
        {t("A best sign is always found, so each varga is also scored on random dates for the same events. Only a fit that random dates seldom reach says something about the birth time; with several vargas checked at once, expect one weak fit by chance.")}
      </p>
    </section>
  );
}
