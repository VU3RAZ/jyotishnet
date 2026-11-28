// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { useEffect, useRef, useState } from "react";
import { t } from "@/lib/i18n";

export const SOURCE_URL = "https://github.com/VU3RAZ/jyotishnet";

/** What the program is, its licence and where its source is (the AGPL asks that every
 * user, including over a network, be offered the source). */
export function AboutBox() {
  const ref = useRef<HTMLDialogElement>(null);
  const [version, setVersion] = useState<string | null>(null);
  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then((h) => setVersion(h.version ?? null)).catch(() => {});
  }, []);
  return (
    <>
      <button type="button" className="about-open" onClick={() => ref.current?.showModal()}>{t("About")}</button>
      <dialog ref={ref} className="about" aria-labelledby="about-h"
        onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
        <div className="about-body">
          <svg className="about-mark" width="56" height="56" viewBox="0 0 30 30" aria-hidden="true">
            <circle cx="15" cy="15" r="12" fill="none" stroke="var(--haldi)" strokeWidth="3" strokeDasharray="0.9 1.893" />
            <circle cx="15" cy="15" r="5.5" fill="none" stroke="var(--ink)" strokeWidth="1.2" />
            <circle cx="15" cy="15" r="1.6" fill="var(--sindoor)" />
          </svg>
          <h2 id="about-h">JyotishNet {version && <span className="about-version">{version}</span>}</h2>
          <p>{t("A workbench for Jyotisha: charts and vargas, birth-time rectification, yogas, strengths, dashas and readings, each drawn from the classical texts it cites.")}</p>
          <p className="about-caution">{t("Yoga and event rules are drafts awaiting review by a Jyotish scholar. A reading shows what the texts weigh for a topic, not what will happen.")}</p>
          <h3>{t("Licence and source")}</h3>
          <p>{t("JyotishNet is free software under the GNU Affero General Public License, version 3 or later. You may use, study, share and change it; whoever passes it on, or lets others use it over a network, must offer them its source code.")}</p>
          <p><a href={SOURCE_URL} target="_blank" rel="noopener noreferrer">{SOURCE_URL.replace("https://", "")}</a></p>
          <h3>{t("Made with")}</h3>
          <ul>
            <li>{t("Swiss Ephemeris by Astrodienst, under the AGPL")}</li>
            <li>{t("Tiro Devanagari Hindi and Mukta type, under the SIL Open Font License")}</li>
          </ul>
          <form method="dialog"><button type="submit" className="primary">{t("Close")}</button></form>
        </div>
      </dialog>
    </>
  );
}
