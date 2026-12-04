# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Birth-time stability of a chart's conclusions (design doc, Layer 1 "Birth-time
uncertainty"; M6, docs/runs/ensemble-1).

A recorded birth time is uncertain by a window set from its Rodden rating: AA ±2 min,
A ±5, B ±15, C ±30. The chart is built at K = 16 times spread evenly over the window
(the midpoints of 16 equal slices), and each conclusion shown for the recorded time is
scored by how many of the 16 agree with it ("D9 Lagna 9/16"). On 20,000 synthetic
charts per rating this share matched the share of the window in which the conclusion
holds (ensemble-1), so 12/16 means "right if the birth fell in about 75% of the window".

The count is taken against the value at the recorded time (what the app shows), not
the ensemble's modal value; the other values and their counts are listed with it.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .chart import Chart, build_chart
from .config import DEFAULT_CONFIG, SchoolConfig
from .constants import SHODASHAVARGA
from .timeutil import BirthData

RATING_WINDOW_MIN = {"AA": 2.0, "A": 5.0, "B": 15.0, "C": 30.0}
K = 16
GRAHAS = ["Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke"]


def offsets(window_min: float, k: int = K) -> list[float]:
    """Minutes from the recorded time: the midpoints of k equal slices of ±window."""
    return [-window_min + 2 * window_min * (i + 0.5) / k for i in range(k)]


def window_of(rating: str | None, window_min: float | None = None) -> float:
    if window_min is not None:
        return float(window_min)
    if rating is None:
        return RATING_WINDOW_MIN["C"]          # unrated: as C (design doc)
    try:
        return RATING_WINDOW_MIN[rating]
    except KeyError:
        raise ValueError(f"Unknown birth-time rating {rating!r}; use AA, A, B or C") from None


@dataclass
class Vote:
    value: object                 # the conclusion at the recorded time
    count: int                    # how many of the K charts agree with it
    others: dict                  # the other values the ensemble gives, with their counts

    def to_dict(self) -> dict:
        return {"value": self.value, "count": self.count,
                **({"others": {str(k): v for k, v in self.others.items()}} if self.others else {})}


def vote(shown: object, values: list) -> Vote:
    c = Counter(values)
    n = c.pop(shown, 0)
    return Vote(shown, n, dict(c.most_common()))


def ensemble(birth: BirthData, window_min: float, cfg: SchoolConfig = DEFAULT_CONFIG,
             vargas: list[int] | None = None, k: int = K) -> tuple[Chart, list[Chart]]:
    """The chart at the recorded time and the k charts across the window."""
    vargas = vargas or list(SHODASHAVARGA)
    return (build_chart(birth, cfg, vargas),
            [build_chart(birth.shifted(o), cfg, vargas) for o in offsets(window_min, k)])


def chart_stability(birth: BirthData, window_min: float, cfg: SchoolConfig = DEFAULT_CONFIG,
                    vargas: list[int] | None = None, yogas: bool = True, yoga_options=None,
                    k: int = K) -> dict:
    """Votes for the Lagna and each graha's sign in every varga, D1 dignity, and (with
    `yogas`) each yoga's presence (present and not cancelled)."""
    vargas = vargas or list(SHODASHAVARGA)
    centre, charts = ensemble(birth, window_min, cfg, vargas, k)
    out: dict = {"window_min": window_min, "k": k, "offsets_min": [round(o, 4) for o in offsets(window_min, k)]}
    out["lagna"] = {str(v): vote(centre.lagna.vargas[v], [c.lagna.vargas[v] for c in charts]).to_dict()
                    for v in vargas}
    out["grahas"] = {p: {str(v): vote(centre.grahas[p].vargas[v], [c.grahas[p].vargas[v] for c in charts]).to_dict()
                         for v in vargas} for p in GRAHAS}
    out["dignity"] = {p: vote(centre.grahas[p].dignity, [c.grahas[p].dignity for c in charts]).to_dict()
                      for p in GRAHAS}
    if yogas:
        from .yogas import find_yogas

        def formed(chart: Chart, b: BirthData) -> dict[str, bool]:
            return {y.id: y.present and not y.cancelled
                    for y in find_yogas(chart, include_absent=True, options=yoga_options, birth=b, cfg=cfg)}
        at = formed(centre, birth)
        each = [formed(c, birth.shifted(o)) for c, o in zip(charts, offsets(window_min, k))]
        out["yogas"] = {y: vote(v, [e[y] for e in each]).to_dict() for y, v in at.items()}
    return out


def unstable_count(st: dict) -> dict[str, int]:
    """How many conclusions are not unanimous, by kind (for a one-line summary)."""
    k = st["k"]
    return {"lagna": sum(v["count"] < k for v in st["lagna"].values()),
            "grahas": sum(v["count"] < k for p in st["grahas"].values() for v in p.values()),
            "yogas": sum(v["count"] < k for v in st.get("yogas", {}).values())}
