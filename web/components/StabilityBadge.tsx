// SPDX-License-Identifier: AGPL-3.0-or-later
"use client";

// Birth-time stability (M6): how many of the 16 charts spread over the birth-time
// window agree with what is shown ("9/16"). Shown only when not all of them agree.

import { Vote } from "@/lib/api";
import { t } from "@/lib/i18n";

type Props<T> = {
  vote: Vote<T> | undefined | null;
  k: number;
  windowMin: number;
  /** Names an alternative value for the tooltip (a sign name, "absent", …). */
  name?: (value: string) => string;
};

export function StabilityBadge<T>({ vote, k, windowMin, name }: Props<T>) {
  if (!vote || vote.count >= k) return null;
  const others = Object.entries(vote.others ?? {})
    .map(([v, n]) => `${name ? name(v) : v} ${n}/${k}`).join(", ");
  const title = t("{n} of {k} charts across ±{w} min of the birth time agree", { n: vote.count, k, w: windowMin })
    + (others ? `; ${t("otherwise {others}", { others })}` : "");
  return (
    <span className={`stab-badge${vote.count * 2 < k ? " weak" : ""}`} title={title}>{vote.count}/{k}</span>
  );
}
