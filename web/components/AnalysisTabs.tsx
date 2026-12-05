// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

import { KeyboardEvent, ReactNode, useRef } from "react";
import { N, t } from "@/lib/i18n";

/** The workspaces: one question each (the chart itself; what the books say; what runs on a date; the birth time). */
export type Workspace = "chart" | "reading" | "timing" | "rectify";
export const WORKSPACES: { id: Workspace; label: string }[] = [
  { id: "chart", label: N("Chart") }, { id: "reading", label: N("Reading") },
  { id: "timing", label: N("Timing") }, { id: "rectify", label: N("Rectify birth time") },
];

/** The chart workspace's own tabs. */
export type TabId = "positions" | "vargas" | "yogas" | "ashtakavarga" | "shadbala";
export const CHART_TABS: { id: TabId; label: string }[] = [
  { id: "positions", label: N("Positions") }, { id: "vargas", label: N("Vargas") },
  { id: "yogas", label: N("Yogas") }, { id: "ashtakavarga", label: N("Ashtakavarga") },
  { id: "shadbala", label: N("Strengths") },
];

/** A row of tabs with its panel (arrow keys move between tabs). */
export function Tabs<T extends string>({ tabs, tab, onTab, label, id, className, children, busy }: {
  tabs: { id: T; label: string }[]; tab: T; onTab: (t: T) => void; label: string; id: string;
  className?: string; children: ReactNode; busy?: boolean;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  function key(e: KeyboardEvent, i: number) {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const j = (i + d + tabs.length) % tabs.length;
    onTab(tabs[j].id);
    refs.current[j]?.focus();
  }
  return (
    <section className={className ?? "analysis"}>
      <div role="tablist" aria-label={label} className="tabs">
        {tabs.map((tab_, i) => (
          <button key={tab_.id} ref={(el) => { refs.current[i] = el; }} role="tab" type="button"
            id={`${id}-tab-${tab_.id}`} aria-selected={tab === tab_.id} aria-controls={`${id}-panel`}
            tabIndex={tab === tab_.id ? 0 : -1} onClick={() => onTab(tab_.id)} onKeyDown={(e) => key(e, i)}>
            {t(tab_.label)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-tab-${tab}`} aria-busy={busy ?? false}
        className="tab-panel">
        {children}
      </div>
    </section>
  );
}
