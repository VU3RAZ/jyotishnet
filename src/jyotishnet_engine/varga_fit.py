# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Which Lagna of each varga do the life events support? (M6 with rectification.)

Within the birth-time window a varga's Lagna may take several signs (the D9 Lagna
changes about every 13 minutes, the D60 Lagna every two). The stability badges say how
much of the window each sign covers; this module asks which of them the person's dated
life events support.

For every varga, the events judged from it are those whose rule (rules/btr_events.yaml)
names it as the event's governing varga with houses to count there: D9 for marriage
(7th), D7 for children (5th), D10 for career (10th), D4 for relocation or property,
D3 for siblings, D16 for vehicles, D20 for spiritual events, D24 for education, D12 for
a parent's death; D1 judges every event by its D1 houses. D2 and D30 count no houses
(the rules' notes), and no event type is judged from D27, D40, D45 or D60, so those
vargas show only how much of the window each Lagna covers.

At each candidate time on a grid over the window (121 times, 241 beyond ±30 min), an event scores 1 when
the antardasha lord running on its date lords or occupies one of the event's houses
counted from that varga's Lagna, and 0.5 when the mahadasha lord does (the R1 linking
formula; decision 20: draft, not stated in BPHS). The candidate times are grouped by
the varga's Lagna sign, and each sign gets the mean score of its times.

A best sign is always found, so each varga also gets a significance test: the same
events with random dates (the same scheme as ``btr.significance``), and the share of
random sets whose best sign scores at least as well as the real best. Without it, one
event and four candidate signs would "pick" a Lagna by chance most of the time.

An aid for an astrologer, not a proof; the event rules are drafts pending review.
"""

from __future__ import annotations

import random
import zlib
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date

from .btr import NULL_MARGIN_DAYS, _event_jd, _links_in, event_rules
from .chart import Chart, build_chart
from .config import DEFAULT_CONFIG, SchoolConfig
from .constants import SHODASHAVARGA
from .dasha import vimshottari
from .timeutil import BirthData

GRAHAS = ("Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke")
POINTS = 121                       # candidate times over a window up to ±30 min
POINTS_WIDE = 241                  # wider windows (to ±2 h): one time a minute at most


def judged_in(varga: int) -> dict[str, tuple[int, ...]]:
    """Event types judged from a varga and the houses counted there."""
    rules = event_rules()
    if varga == 1:
        return {k: r.d1_houses for k, r in rules.items() if r.d1_houses}
    return {k: r.varga_houses for k, r in rules.items() if r.varga == varga and r.varga_houses}


@dataclass
class _Time:
    offset_min: float
    chart: Chart
    starts: list[float]
    ends: list[float]
    lords: list[tuple[str, str]]

    def lords_at(self, jd: float) -> tuple[str | None, str | None]:
        i = bisect_right(self.starts, jd) - 1
        if i < 0 or jd >= self.ends[i]:
            return None, None
        return self.lords[i]


def _time(birth: BirthData, offset_min: float, cfg: SchoolConfig, vargas: list[int]) -> _Time:
    c = build_chart(birth.shifted(offset_min), cfg, vargas)
    flat = sorted((ad.start_jd, ad.end_jd, md.lord, ad.lord)
                  for md in vimshottari(c.grahas["Mo"].longitude, c.jd_ut, cfg, levels=2) for ad in md.children)
    return _Time(offset_min, c, [f[0] for f in flat], [f[1] for f in flat], [(f[2], f[3]) for f in flat])


def _null_dates(birth: BirthData, events: list[tuple[str, date]], shuffles: int) -> list[list[date]]:
    """Random dates for the events, as btr.significance draws them (seeded by the chart)."""
    days = [d.toordinal() for _, d in events]
    lo = max(birth.local_datetime.date().toordinal() + 1, min(days) - NULL_MARGIN_DAYS)
    hi = max(lo, max(days) + NULL_MARGIN_DAYS)
    seed = zlib.crc32(repr(("varga", birth.local_datetime.isoformat(), birth.latitude, birth.longitude,
                            sorted((t, d.isoformat()) for t, d in events))).encode())
    rng = random.Random(seed)
    return [[date.fromordinal(rng.randint(lo, hi)) for _ in events] for _ in range(shuffles)]


def varga_fit(birth: BirthData, events: list[tuple[str, date]], window_min: float,
              cfg: SchoolConfig = DEFAULT_CONFIG, vargas: list[int] | None = None,
              shuffles: int = 200, points: int | None = None) -> dict:
    vargas = vargas or list(SHODASHAVARGA)
    n = (points or (POINTS if window_min <= 30 else POINTS_WIDE)) // 2
    times = [_time(birth, window_min * i / n, cfg, vargas) for i in range(-n, n + 1)]
    rules = event_rules()
    jds = [_event_jd(birth, d, cfg) for _, d in events]
    nulls = _null_dates(birth, events, shuffles) if events and shuffles else []
    null_jds = [[_event_jd(birth, d, cfg) for d in ds] for ds in nulls]
    out = []
    for v in vargas:
        judged = judged_in(v)
        idx = [i for i, (e, _) in enumerate(events) if e in judged]
        # Grahas linked to each judged event type at each time (lord or occupant of its houses).
        linked = [{e: frozenset(g for g in GRAHAS if _links_in(t.chart, v, judged[e], g)) for e in judged}
                  for t in times]

        def scores(event_jds: list[float]) -> list[float]:
            out_ = []
            for t, lk in zip(times, linked):
                s = 0.0
                for i in idx:
                    md, ad = t.lords_at(event_jds[i])
                    s += (1.0 if ad in lk[events[i][0]] else 0.0) + (0.5 if md in lk[events[i][0]] else 0.0)
                out_.append(s)
            return out_

        signs = [t.chart.lagna.vargas[v] for t in times]
        groups: dict[int, list[int]] = {}
        for i, s in enumerate(signs):
            groups.setdefault(s, []).append(i)

        def best_mean(sc: list[float]) -> float:
            return max(sum(sc[i] for i in g) / len(g) for g in groups.values())

        real = scores(jds)
        options = []
        for s, g in sorted(groups.items(), key=lambda kv: kv[1][0]):
            mid = times[g[len(g) // 2]]
            per = []
            for i in idx:
                md, ad = mid.lords_at(jds[i])
                lk = linked[g[len(g) // 2]][events[i][0]]
                per.append({"event": events[i][0], "date": events[i][1].isoformat(), "mahadasha": md,
                            "antardasha": ad, "maha_linked": md in lk, "antar_linked": ad in lk,
                            "score": (1.0 if ad in lk else 0.0) + (0.5 if md in lk else 0.0)})
            spans, start = [], g[0]                       # contiguous runs (a fast Lagna comes back)
            for a_, b_ in zip(g, g[1:] + [None]):
                if b_ != a_ + 1:
                    spans.append([round(times[start].offset_min, 2), round(times[a_].offset_min, 2)])
                    start = b_
            options.append({"sign": s, "share": round(len(g) / len(times), 4), "spans": spans,
                            "recorded": n in g, "score": round(sum(real[i] for i in g) / len(g), 3),
                            "events": per})
        row: dict = {"varga": v, "judged": list(judged), "events": len(idx), "max_score": 1.5 * len(idx),
                     "options": options, "best": None, "significance": None,
                     "signs": signs, "scores": real}           # per candidate time (offsets_min)
        if idx and len(groups) > 1:
            top = max(o["score"] for o in options)
            leaders = [o["sign"] for o in options if o["score"] == top]
            row["best"] = leaders[0] if len(leaders) == 1 and top > 0 else None
            if null_jds:
                rb = best_mean(real)
                at_least = sum(1 for nj in null_jds if best_mean(scores(nj)) >= rb - 1e-9)
                p = (1 + at_least) / (len(null_jds) + 1)
                row["significance"] = {"shuffles": len(null_jds), "random_at_least": at_least,
                                       "p_value": round(p, 4),
                                       "verdict": "unlikely by chance" if p <= 0.05 else "weak" if p <= 0.2
                                       else "no signal"}
        out.append(row)
    return {"window_min": window_min, "points": len(times), "events": len(events), "vargas": out,
            "offsets_min": [round(t.offset_min, 4) for t in times],
            "rules": "R1 links (rules/btr_events.yaml; draft, not stated in BPHS)"}
