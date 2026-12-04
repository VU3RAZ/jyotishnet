# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Transit verse cards (Phaladeepika ch. 26) matched against the sky on a date.

The cards (rules/classical/phaladeepika_26_gochara.yaml) give each planet's results
in each house from the natal Moon. The houses, vedha and Ashtakavarga bindus come from
transits.gochara (checked against Jagannatha Hora); this module applies the chapter's
rules on top (see the cards' header): vedha, aspects (verse 30), dignity and
combustion (31-32), bindus (41; ch. 23, 9-11), and when in the sign each planet acts
(verse 25). It writes no prose. Status: draft, as the cards.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .chart import Chart
from .classical import Result, load
from .config import DEFAULT_CONFIG, SchoolConfig
from .constants import NATURAL_ENEMIES
from .dignity import dignity
from .ephemeris import body_longitude
from .timeutil import jd_to_datetime
from .transits import GRAHAS9, gochara, sign_entry
from .yogas import COMBUST_ORB, COMBUST_ORB_RETRO, Context

RULES = "phaladeepika_26_gochara"
GRAHAS7 = ("Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa")
NAMES = {"Su": "Sun", "Mo": "Moon", "Ma": "Mars", "Me": "Mercury", "Ju": "Jupiter", "Ve": "Venus",
         "Sa": "Saturn", "Ra": "Rahu", "Ke": "Ketu"}
# Verse 25: the decanate (0, 1, 2) in which a planet acts; None: throughout the sign.
ACTIVE_DECANATE = {"Su": 0, "Ma": 0, "Ju": 1, "Ve": 1, "Mo": 2, "Sa": 2, "Me": None, "Ra": None, "Ke": None}
STRONG = ("exalted", "moolatrikona", "own")
FAST = {"Mo": 0.02, "Su": 0.25, "Me": 0.25, "Ve": 0.25}   # scan steps in days (others 1)


@dataclass
class TransitMatch:
    card: str                      # pd.26.Sa.3
    refs: dict[str, str]           # {"kapoor": "26.22-23"}
    planet: str
    house: int                     # from the natal Moon's sign
    sign: int
    good: bool                     # verse 2
    dignity: str
    bindus: int | None             # own Ashtakavarga bindus in the sign (none for the nodes)
    retrograde: bool
    entered: str                   # the stay in this sign (ISO dates, UT)
    leaves: str
    active_now: bool               # verse 25
    active_spans: list[list[str]]  # [[from, to], ...] within the stay
    evidence: list[str]
    results: list[Result] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _iso(jd: float) -> str:
    return jd_to_datetime(jd).date().isoformat()


def _sign_exit(code: str, jd: float, cfg: SchoolConfig) -> float:
    sign = int(body_longitude(jd, code, cfg) // 30)
    step = FAST.get(code, 1.0)
    t = jd
    while int(body_longitude(t + step, code, cfg) // 30) == sign:
        t += step
    lo, hi = t, t + step
    while hi - lo > 1e-4:
        mid = (lo + hi) / 2
        if int(body_longitude(mid, code, cfg) // 30) == sign:
            lo = mid
        else:
            hi = mid
    return hi


def _active_spans(code: str, start: float, end: float, cfg: SchoolConfig) -> list[list[float]]:
    """Spans of the stay in which the planet is in its acting decanate (verse 25)."""
    dec = ACTIVE_DECANATE[code]
    if dec is None:
        return [[start, end]]
    step = FAST.get(code, 1.0)
    spans: list[list[float]] = []
    t = start
    while t < end:
        inside = int((body_longitude(t, code, cfg) % 30.0) // 10) == dec
        if inside:
            if spans and spans[-1][1] >= t - step * 1.01:
                spans[-1][1] = min(t + step, end)
            else:
                spans.append([t, min(t + step, end)])
        t += step
    return spans


def _combust(ctx: Context, p: str) -> bool:
    if p in ("Su", "Ra", "Ke"):
        return False
    orb = (COMBUST_ORB_RETRO if ctx.retrograde.get(p) else COMBUST_ORB).get(p, COMBUST_ORB[p])
    return abs((ctx.degrees[p] - ctx.degrees["Su"] + 180.0) % 360.0 - 180.0) < orb


def _weight(reads: str, dig: str, spoiled: bool, bindus: int | None) -> float:
    """Open decision (DECISIONS #26): the weight of a result that is not cancelled."""
    if reads == "favours":
        if dig in STRONG:
            return 1.0                                    # verse 31: full
        if bindus is None:
            return 0.5
        return 1.0 if bindus >= 5 else 0.5 if bindus == 4 else 0.25
    if spoiled:
        return 1.0                                        # verse 32: very adverse
    if bindus is None:
        return 0.5
    return 1.0 if bindus <= 2 else 0.5 if bindus == 3 else 0.25


def match(natal: Chart, transit: Chart, cfg: SchoolConfig = DEFAULT_CONFIG,
          with_dates: bool = True) -> list[TransitMatch]:
    """The transit cards that hold on the transit chart's moment, one per planet."""
    data = load(RULES)
    cards = {(c["when"]["planet"], c["when"]["house"]): c for c in data["cards"]}
    g = gochara(natal, transit, cfg, with_murthi=False)
    ctx = Context.from_chart(transit)
    benefics, malefics = set(ctx.benefics), set(ctx.malefics)
    out: list[TransitMatch] = []
    for p in GRAHAS9:
        tp = g[p]
        c = cards[(p, tp.house_from_moon)]
        dig = dignity(p, tp.longitude)
        combust = _combust(ctx, p)
        # the seven planets aspect (verse 30); the nodes are not given aspects here (DECISIONS #26)
        aspecting = [q for q in GRAHAS7 if q != p and ctx.aspects(q, p)]
        ben = [q for q in aspecting if q in benefics]
        mal = [q for q in aspecting if q in malefics]
        enemies = [q for q in aspecting if q in NATURAL_ENEMIES.get(p, ())]
        spoiled = dig in ("debilitated", "enemy") or combust
        bindus = tp.av_score
        ev = [f"{NAMES[p]} transits house {tp.house_from_moon} from the natal Moon "
              f"({'a good house' if c['good'] else 'not a good house'} for it, verse 2)",
              f"dignity: {dig}" + ("; combust" if combust else "") + ("; retrograde" if ctx.retrograde.get(p) else "")]
        if bindus is not None:
            ev.append(f"{bindus} bindus in its own Ashtakavarga in this sign")
        if tp.vedha_from:
            ev.append(f"vedha from {', '.join(NAMES[q] for q in tp.vedha_from)}")
        if aspecting:
            ev.append(f"aspected by {', '.join(NAMES[q] for q in aspecting)}")

        if with_dates:
            entered = sign_entry(p, transit.jd_ut, cfg)
            leaves = _sign_exit(p, transit.jd_ut, cfg)
            spans = _active_spans(p, entered, leaves, cfg)
        else:
            entered = leaves = transit.jd_ut
            spans = []
        dec = ACTIVE_DECANATE[p]
        active = dec is None or int((tp.longitude % 30.0) // 10) == dec
        m = TransitMatch(c["id"], {"kapoor": c["verses"]}, p, tp.house_from_moon, tp.sign, c["good"], dig,
                         bindus, bool(ctx.retrograde.get(p)), _iso(entered), _iso(leaves), active,
                         [[_iso(a), _iso(b)] for a, b in spans], ev, notes=c.get("notes", ""))
        for r in c["results"]:
            reads, handling = r["reads"], r.get("handling", "show")
            why = None
            if reads == "favours":
                if tp.vedha_from:
                    why = f"vedha from {', '.join(NAMES[q] for q in tp.vedha_from)} (verses 3-8)"
                elif mal:
                    why = f"aspect of {', '.join(NAMES[q] for q in mal)}, malefic (verse 30)"
                elif enemies:
                    why = f"aspect of {', '.join(NAMES[q] for q in enemies)}, its enemy (verse 30)"
                elif spoiled:
                    why = ("combust" if combust else dig) + " (verse 32)"
            else:
                if ben:
                    why = f"aspect of {', '.join(NAMES[q] for q in ben)}, benefic (verse 30)"
                elif dig in STRONG:
                    why = f"{dig} (verse 31)"
                elif bindus is not None and bindus >= 5:
                    why = f"{bindus} bindus (verse 41)"
            m.results.append(Result(r["say"], list(r["topics"]), reads, handling,
                                    _weight(reads, dig, spoiled, bindus), why))
        out.append(m)
    return out


def acting(m: TransitMatch, date: str) -> str:
    """Verse 25 on a date (ISO): "now", "later" (its acting part is still ahead in this
    stay), "past" (already behind) or "never" (not reached in this stay)."""
    if m.active_now:
        return "now"
    if not m.active_spans:
        return "never"
    return "later" if any(a > date for a, _ in m.active_spans) else "past"


def for_reading(matches: list[TransitMatch], date: str, include_moon: bool = False,
                timing: str = "verse25") -> list[dict]:
    """Results a transit reading may use: shown, not cancelled, no technical-only topic.
    The Moon changes sign every two or three days and is left out unless asked.
    timing "verse25" (default; DECISIONS #26) keeps a planet only while it acts or
    while its acting part of the sign is still ahead; "whole_stay" keeps them all."""
    from .readings import topics
    technical = {t.id for t in topics().values() if t.technical_only}
    out = []
    for m in matches:
        if m.planet == "Mo" and not include_moon:
            continue
        if timing == "verse25" and acting(m, date) in ("past", "never"):
            continue
        for r in m.results:
            if r.handling == "show" and r.cancelled_by is None and not technical & set(r.topics):
                out.append({"card": m.card, "refs": m.refs, "say": r.say, "topics": r.topics,
                            "reads": r.reads, "weight": r.weight, "planet": m.planet, "house": m.house,
                            "entered": m.entered, "leaves": m.leaves, "active_spans": m.active_spans,
                            "active_now": m.active_now})
    return out
