// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { Chart, Stability } from "@/lib/api";
import { StabilityBadge } from "./StabilityBadge";
import { GRAHA_ORDER, dms } from "@/lib/jyotish";
import { t } from "@/lib/i18n";
import { grahaName, retroMark, signName, term } from "@/lib/vocab";

/** The native's grahas at a glance, beside the charts: sign, degree, nakshatra, house. */
export function GrahaList({ chart, stab }: { chart: Chart; stab?: Stability | null }) {
  const rows = [{ ...chart.lagna, code: "La" }, ...GRAHA_ORDER.map((c) => chart.grahas[c]).filter(Boolean)];
  return (
    <section className="graha-list" aria-labelledby="graha-list-h">
      <h2 id="graha-list-h">{t("Grahas")}</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">{t("Graha")}</th>
            <th scope="col">{t("Sign")}</th>
            <th scope="col" className="num">{t("Degree")}</th>
            <th scope="col">{t("Nakshatra")}</th>
            <th scope="col" className="num">{t("House")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.code} className={p.code === "La" ? "lagna-row" : undefined}>
              <th scope="row">
                {grahaName(p.code)}
                {p.retrograde && p.code !== "Ra" && p.code !== "Ke" &&
                  <span className="retro-tag" title={t("Retrograde")}> {retroMark()}</span>}
              </th>
              <td>
                {signName(p.sign)}
                {stab && <StabilityBadge vote={p.code === "La" ? stab.lagna["1"] : stab.grahas[p.code]?.["1"]}
                  k={stab.k} windowMin={stab.window_min} name={(v) => signName(Number(v))} />}
                {p.dignity === "exalted" && <span className="dig exalted"> {t("exalted")}</span>}
                {p.dignity === "debilitated" && <span className="dig debilitated"> {t("debilitated")}</span>}
                {p.dignity === "own" && <span className="dig own"> {t("own")}</span>}
              </td>
              <td className="num">{dms(p.degree)}</td>
              <td>{term(p.nakshatra)} {p.pada}</td>
              <td className="num">{((p.sign - chart.lagna.sign + 12) % 12) + 1}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
