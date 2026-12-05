# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Declarative yoga rule engine.

Rules live in YAML files under `rules/yogas/`. Each rule has an id, name, group,
source citation, review status and a `when` condition built from the predicates
below; there is no arbitrary code in rule files. Evaluating a rule returns
whether it is present and the chart factors that made it so.

Condition syntax (YAML):
    all: [cond, ...]      any: [cond, ...]      not: cond
    <predicate>: {args}

Points are referred to as planet codes (Su..Ke), "La" for the Lagna, or
"lord:N" for the lord of house N (whole-sign, from the Lagna).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable

import yaml

from .chart import Chart
from .constants import (
    EXALTATION, GRAHA_DRISHTI, MOOLATRIKONA, NATURAL_ENEMIES, NATURAL_FRIENDS, OWN_SIGNS,
    SIGN_LORD, SIGNS, modality,
)
from .i18n import Code, Join, M
from .i18n import ordinal as _ordinal
from .i18n import sign as sign_name

RULES_DIR = Path(__file__).parent / "rules" / "yogas"
GRAHAS7 = ["Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa"]
GRAHAS9 = GRAHAS7 + ["Ra", "Ke"]
KENDRAS = [1, 4, 7, 10]
TRIKONAS = [1, 5, 9]
DUSTHANAS = [6, 8, 12]


def ordinal(n: int) -> M:
    return _ordinal(n)


def codes(points) -> list[Code]:
    return [Code(p) for p in points]


# Words in evidence strings, as the English has always spelled them.
DIGNITY = {"exalted": M("exalted"), "debilitated": M("debilitated"), "moolatrikona": M("moolatrikona"),
           "own": M("own"), "friend": M("friend"), "enemy": M("enemy"), "other": M("other"), "node": M("node")}
RELATION = {"conjunction": M("conjunction"), "mutual_aspect": M("mutual_aspect"), "aspect": M("aspect"),
            "exchange": M("exchange")}
MODALITY = {"movable": M("movable"), "fixed": M("fixed"), "dual": M("dual")}
NONE = M("none")


# Combustion orbs (degrees from the Sun; Surya Siddhanta as given in BPHS commentaries);
# Mercury and Venus have smaller orbs when retrograde.
COMBUST_ORB = {"Mo": 12.0, "Ma": 17.0, "Me": 14.0, "Ju": 11.0, "Ve": 10.0, "Sa": 15.0}
COMBUST_ORB_RETRO = {"Me": 12.0, "Ve": 8.0}


@dataclass(frozen=True)
class YogaOptions:
    """School choices inside yoga rules (docs/DECISIONS.md, Yoga strength conditions).

    strong_lord: when a rule asks for a strong planet (BPHS's "balavan" Lagna lord in
        Lakshmi and Kahala yogas): "dignity" = exalted, moolatrikona or own sign, or in a
        kendra or trikona from the Lagna, and not debilitated; "shadbala" = Shadbala at
        least the planet's required rupas (BPHS ch. 27).
    gajakesari: "bphs" = Jupiter in a kendra from the Moon (BPHS; also Jagannatha Hora
        8.0's yoga list); "phaladeepika" = also a benefic other than the Moon conjoining
        or aspecting Jupiter, and Jupiter not debilitated, combust or in an enemy's sign
        (Phaladeepika ch. 6; B. V. Raman, Three Hundred Important Combinations, no. 1).
    """
    strong_lord: str = "dignity"
    gajakesari: str = "bphs"

    def __post_init__(self) -> None:
        if self.strong_lord not in ("dignity", "shadbala"):
            raise ValueError('strong_lord must be "dignity" or "shadbala"')
        if self.gajakesari not in ("bphs", "phaladeepika"):
            raise ValueError('gajakesari must be "bphs" or "phaladeepika"')


# --------------------------------------------------------------------- context

SPECIAL_NAMES = {"Dh": "Dhooma", "Vy": "Vyatipata", "Pv": "Parivesha", "IC": "Indra Chapa", "UK": "Upaketu",
                 "Kl": "Kaala", "Mr": "Mrityu", "AP": "Artha Prahara", "YG": "Yama Ghantaka", "Gk": "Gulika",
                 "Md": "Maandi", "SL": "Sree Lagna", "IL": "Indu Lagna", "VL": "Varnada Lagna", "BB": "Bhrigu Bindu",
                 "BL": "Bhava Lagna", "HL": "Hora Lagna", "GL": "Ghati Lagna", "PP": "Pranapada", "ViL": "Vighati Lagna"}
ARUDHA_ALIAS = {"AL": "A1", "UL": "A12"}
KARAKA_NAMES = {"AK": "Atmakaraka", "AmK": "Amatyakaraka", "BK": "Bhratrikaraka", "MK": "Matrikaraka",
                "PiK": "Pitrikaraka", "PK": "Putrakaraka", "GK": "Gnatikaraka", "DK": "Darakaraka"}


@dataclass
class Context:
    lagna: int                         # sign 0..11
    signs: dict[str, int]              # graha -> sign
    degrees: dict[str, float]          # graha -> longitude
    moon_benefic: bool = True
    mercury_benefic: bool = True
    options: YogaOptions = field(default_factory=YogaOptions)
    retrograde: dict[str, bool] = field(default_factory=dict)
    shadbala_ratio: dict[str, float] | None = None    # rupas / required, for strong_lord="shadbala"
    lagna_degree: float | None = None                 # the Lagna's longitude (for its Navamsa)
    special: dict[str, float] = field(default_factory=dict)   # upagrahas, special lagnas (chart.special)
    karakas: dict[str, str] = field(default_factory=dict)     # chara karakas {"AK": "Sa", ...}
    arudhas: list[int] = field(default_factory=list)          # signs of A1 (AL) .. A12 (UL)
    period: dict[str, str] = field(default_factory=dict)       # running dasa lords {"MD": "Ju", "AD": "Sa"}

    @classmethod
    def from_chart(cls, chart: Chart, options: YogaOptions | None = None, birth=None,
                   cfg=None) -> "Context":
        """`birth` (and `cfg`) are needed only for options.strong_lord == "shadbala"."""
        options = options or YogaOptions()
        signs = {k: p.sign for k, p in chart.grahas.items()}
        degs = {k: p.longitude for k, p in chart.grahas.items()}
        arc = abs((degs["Mo"] - degs["Su"] + 180) % 360 - 180)
        moon_benefic = arc >= 90.0              # Shukla to Krishna Ashtami (JHora's rule)
        # Mercury is malefic in a sign with Mars, Saturn, Rahu, Ketu or a malefic Moon.
        # (Shadbala follows JHora's own convention instead; see ShadbalaOptions.)
        from .shadbala import ShadbalaOptions, mercury_is_malefic
        ratio = None
        if options.strong_lord == "shadbala":
            if birth is None:
                raise ValueError('strong_lord="shadbala" needs the birth data')
            from .chart import build_chart
            from .config import DEFAULT_CONFIG
            from .shadbala import REQUIRED_RUPAS, shadbala
            cfg = cfg or DEFAULT_CONFIG
            full = build_chart(birth, cfg, [1, 2, 3, 7, 9, 12, 30])
            ratio = {p: s.rupas / REQUIRED_RUPAS[p] for p, s in shadbala(full, birth, cfg).items()}
        retro = {k: bool(p.retrograde) for k, p in chart.grahas.items()}
        return cls(chart.lagna.sign, signs, degs, moon_benefic,
                   not mercury_is_malefic(signs, moon_benefic, ShadbalaOptions(mercury_rule="any")),
                   options, retro, ratio, chart.lagna.longitude,
                   {k: p.longitude for k, p in chart.special.items()}, dict(chart.karakas), list(chart.arudhas))

    @classmethod
    def from_signs(cls, lagna: int, signs: dict[str, int], **kw) -> "Context":
        """Build a context from signs only (for tests); degrees at 15 deg of each sign."""
        full = dict(signs)
        if "Ra" in full and "Ke" not in full:
            full["Ke"] = (full["Ra"] + 6) % 12
        return cls(lagna, full, {k: s * 30 + 15.0 for k, s in full.items()}, **kw)

    # --- helpers
    def sign_of(self, point: str) -> int:
        if point == "La":
            return self.lagna
        if point.startswith("house:"):
            return (self.lagna + int(point[6:]) - 1) % 12
        if point.startswith("dispositor:"):
            return self.signs[SIGN_LORD[self.sign_of(point[11:])]]
        if point.startswith("lord:"):
            return self.signs[self.lord(int(point[5:]))]
        if point.startswith("karaka:"):
            return self.signs[self.karakas[point[7:]]]
        if point.startswith("period:"):
            return self.signs[self.period[point[7:]]]
        if point in ARUDHA_ALIAS or (point[:1] == "A" and point[1:].isdigit()):
            return self.arudhas[int(ARUDHA_ALIAS.get(point, point)[1:]) - 1]
        if point == "karakamsa":
            return self.navamsa(self.karakas["AK"])
        if point in self.special:
            return int(self.special[point] // 30) % 12
        return self.signs[point]

    def lord(self, house: int) -> str:
        return SIGN_LORD[(self.lagna + house - 1) % 12]

    def navamsa(self, point: str) -> int:
        """The Navamsa sign (D9) of a planet, a lord ("lord:7") or the Lagna."""
        from .vargas import varga_sign
        if point == "La":
            lon = self.lagna_degree if self.lagna_degree is not None else self.lagna * 30 + 15.0
        elif point in self.special:
            lon = self.special[point]
        else:
            lon = self.degrees[_resolve(self, point)]
        return varga_sign(lon, 9)

    def house(self, planet: str, ref: str = "La") -> int:
        return (self.sign_of(planet) - self.sign_of(ref)) % 12 + 1

    @property
    def benefics(self) -> list[str]:
        out = ["Ju", "Ve"]
        if self.mercury_benefic:
            out.append("Me")
        if self.moon_benefic:
            out.append("Mo")
        return out

    @property
    def malefics(self) -> list[str]:
        return [p for p in GRAHAS9 if p not in self.benefics]

    @staticmethod
    def label(spec, exclude=()) -> M:
        """Readable name of a planet group, for evidence strings."""
        if isinstance(spec, list):
            return Join("/", codes(spec))
        name = {"grahas7": M("planets"), "grahas9": M("planets or nodes"), "benefics": M("benefics"),
                "malefics": M("malefics"), "malefics7": M("malefics"),
                "benefics_no_moon": M("benefics other than the Moon")}.get(spec, spec)
        return M("{name} other than {ex}", name=name, ex=Join("/", codes(exclude))) if exclude else name

    def group(self, spec) -> list[str]:
        if isinstance(spec, list):                        # planets, or points such as lord:10
            return [_resolve(self, q) for q in spec]
        return {"grahas7": GRAHAS7, "grahas9": GRAHAS9, "benefics": self.benefics,
                "malefics": self.malefics,
                "malefics7": [p for p in self.malefics if p in GRAHAS7],
                "benefics_no_moon": [p for p in self.benefics if p != "Mo"]}[spec]

    def dignity(self, planet: str) -> str:
        if planet in ("Ra", "Ke"):
            return "node"
        sign = self.signs[planet]
        deg = self.degrees[planet] % 30
        ex_sign, _ = EXALTATION[planet]
        if sign == ex_sign:
            return "exalted"
        if sign == (ex_sign + 6) % 12:
            return "debilitated"
        mt_sign, a, b = MOOLATRIKONA[planet]
        if sign == mt_sign and a <= deg < b:
            return "moolatrikona"
        if sign in OWN_SIGNS[planet]:
            return "own"
        return "other"

    def aspects(self, a: str, b: str) -> bool:
        """Graha drishti of planet a on the sign of point b (whole-sign)."""
        if a not in GRAHA_DRISHTI:
            return False
        h = (self.sign_of(b) - self.signs[a]) % 12 + 1
        return h in GRAHA_DRISHTI[a]

    def name(self, point: str) -> M:
        if point == "La":
            return M("Lagna")
        if point.startswith("lord:"):
            return M("{n} lord ({p})", n=ordinal(int(point[5:])), p=Code(self.lord(int(point[5:]))))
        if point.startswith("house:"):
            return M("the {n} house", n=ordinal(int(point[6:])))
        if point.startswith("dispositor:"):
            return M("dispositor of {p} ({d})", p=self.name(point[11:]), d=Code(SIGN_LORD[self.sign_of(point[11:])]))
        if point.startswith("karaka:"):
            return M("{k} ({p})", k=M(KARAKA_NAMES[point[7:]]), p=Code(self.karakas[point[7:]]))
        if point in ARUDHA_ALIAS or (point[:1] == "A" and point[1:].isdigit()):
            return M("arudha of the {n} house", n=ordinal(int(ARUDHA_ALIAS.get(point, point)[1:])))
        if point == "karakamsa":
            return M("Karakamsa")
        if point == "period:MD":
            return M("Mahadasha lord ({p})", p=Code(self.period["MD"]))
        if point == "period:AD":
            return M("Antardasha lord ({p})", p=Code(self.period["AD"]))
        if point == "period:PD":
            return M("Pratyantardasha lord ({p})", p=Code(self.period["PD"]))
        if point == "period:SD":
            return M("Sookshma dasha lord ({p})", p=Code(self.period["SD"]))
        if point == "period:PRD":
            return M("Prana dasha lord ({p})", p=Code(self.period["PRD"]))
        if point.startswith("starlord:"):
            return M("lord of the {n} nakshatra from the Moon's ({p})", n=ordinal(int(point[9:])), p=Code(_resolve(self, point)))
        if point in SPECIAL_NAMES:
            return M(SPECIAL_NAMES[point])
        return Code(point)


def _resolve(ctx: Context, point: str) -> str:
    if point.startswith("lord:"):
        return ctx.lord(int(point[5:]))
    if point.startswith("karaka:"):
        return ctx.karakas[point[7:]]
    if point.startswith("period:"):
        return ctx.period[point[7:]]
    if point.startswith("starlord:"):                   # Vimshottari lord of the Nth nakshatra from the Moon's
        from .dasha import VIMSHOTTARI_LORDS
        n = int(ctx.degrees["Mo"] // (360.0 / 27)) + int(point[9:]) - 1
        return VIMSHOTTARI_LORDS[n % 9]                 # Ashvini (0) is Ketu's
    if point.startswith("dispositor:"):                 # lord of the sign the planet is in
        return SIGN_LORD[ctx.signs[_resolve(ctx, point[11:])]]
    return point


# ------------------------------------------------------------------ predicates

Result = tuple[bool, list[str]]
PREDICATES: dict[str, Callable[[Context, dict], Result]] = {}


def predicate(fn: Callable[[Context, dict], Result]) -> Callable[[Context, dict], Result]:
    PREDICATES[fn.__name__] = fn
    return fn


@predicate
def dignity(ctx: Context, a: dict) -> Result:
    """Dignity in: exalted, moolatrikona, own, debilitated, or "friend" / "enemy" (sign of
    a natural friend / enemy)."""
    p = _resolve(ctx, a["planet"])
    d = ctx.dignity(p)
    if d == "other" and p in NATURAL_FRIENDS and SIGN_LORD[ctx.signs[p]] in NATURAL_FRIENDS[p]:
        d = "friend"
    elif d == "other" and p in NATURAL_ENEMIES and SIGN_LORD[ctx.signs[p]] in NATURAL_ENEMIES[p]:
        d = "enemy"
    return d in a["in"], [M("{p} {d} in {s}", p=ctx.name(a["planet"]), d=DIGNITY[d], s=sign_name(ctx.signs[p]))]


@predicate
def in_house(ctx: Context, a: dict) -> Result:
    """Point (or every point in `planets`) in one of `houses` counted from `from`."""
    ref = a.get("from", "La")
    pts = a.get("planets", [a.get("planet")])
    ev, ok = [], True
    for pt in pts:
        h = ctx.house(_resolve(ctx, pt), ref)
        ok &= h in a["houses"]
        ev.append(M("{p} in {h} from {ref}", p=ctx.name(pt), h=ordinal(h), ref=ctx.name(ref)))
    return ok, ev


@predicate
def occupants(ctx: Context, a: dict) -> Result:
    """Count planets of a group in given houses from a reference.

    mode: "any" (at least one), "none", "all" (every planet of the group is there),
    or min/max counts.
    """
    ref = a.get("from", "La")
    grp = [p for p in ctx.group(a.get("of", "grahas7")) if p not in a.get("exclude", [])]
    if ref in grp:
        grp.remove(ref)
    there = [p for p in grp if ctx.house(p, ref) in a["houses"]]
    mode = a.get("mode", "any")
    if mode == "any":
        ok = bool(there)
    elif mode == "none":
        ok = not there
    elif mode == "all":
        ok = len(there) == len(grp)
    else:
        raise ValueError(mode)
    if "min" in a:
        ok = ok and len(there) >= a["min"]
    hs = Join("/", [ordinal(h) for h in a["houses"]])
    desc = Join(", ", codes(there)) if there else NONE
    who = ctx.label(a.get("of", "grahas7"), a.get("exclude", ()))
    return ok, [M("{who} in the {hs} from {ref}: {desc}", who=who, hs=hs, ref=ctx.name(ref), desc=desc)]


@predicate
def conjunct(ctx: Context, a: dict) -> Result:
    pts = [_resolve(ctx, p) for p in a["planets"]]
    s = {ctx.signs[p] for p in pts}
    return len(s) == 1, [M("{ps} together in {s}", ps=Join(" + ", codes(a["planets"])), s=sign_name(ctx.signs[pts[0]]))
                         if len(s) == 1 else M("{ps} not conjunct", ps=Join(M(" and "), codes(a["planets"])))]


def _relations(ctx: Context, x: str, y: str) -> list[str]:
    out = []
    if ctx.signs[x] == ctx.signs[y]:
        out.append("conjunction")
    if ctx.aspects(x, y) and ctx.aspects(y, x):
        out.append("mutual_aspect")
    elif ctx.aspects(x, y) or ctx.aspects(y, x):
        out.append("aspect")
    if SIGN_LORD[ctx.signs[x]] == y and SIGN_LORD[ctx.signs[y]] == x:
        out.append("exchange")
    return out


@predicate
def related(ctx: Context, a: dict) -> Result:
    """Sambandha between two points: conjunction, mutual aspect, exchange (or aspect)."""
    x, y = _resolve(ctx, a["a"]), _resolve(ctx, a["b"])
    types = a.get("types", ["conjunction", "mutual_aspect", "exchange"])
    if x == y:
        return a.get("same_planet_counts", True), [M("{a} is also {b}", a=ctx.name(a["a"]), b=ctx.name(a["b"]))]
    found = [r for r in _relations(ctx, x, y) if r in types]
    return bool(found), [M("{a} and {b}: {rel}", a=ctx.name(a["a"]), b=ctx.name(a["b"]),
                           rel=Join(", ", [RELATION[r] for r in found]) if found else M("no relation"))]


@predicate
def lords_related(ctx: Context, a: dict) -> Result:
    """Any lord of `houses_a` related to any lord of `houses_b` (distinct houses)."""
    types = a.get("types", ["conjunction", "mutual_aspect", "exchange"])
    ev = []
    for ha in a["houses_a"]:
        for hb in a["houses_b"]:
            if ha == hb:
                continue
            x, y = ctx.lord(ha), ctx.lord(hb)
            if x == y:
                if a.get("same_planet_counts", False):
                    ev.append(M("{x} lords both the {a} and {b}", x=Code(x), a=ordinal(ha), b=ordinal(hb)))
                continue
            found = [r for r in _relations(ctx, x, y) if r in types]
            if found:
                ev.append(M("{a} lord {x} and {b} lord {y}: {rel}", a=ordinal(ha), x=Code(x), b=ordinal(hb),
                            y=Code(y), rel=Join(", ", [RELATION[r] for r in found])))
    return bool(ev), sorted(set(ev))


@predicate
def lord_in_house(ctx: Context, a: dict) -> Result:
    lord = ctx.lord(a["house"])
    h = ctx.house(lord, a.get("from", "La"))
    return h in a["houses"], [M("{n} lord {p} in {h}", n=ordinal(a["house"]), p=Code(lord), h=ordinal(h))]


@predicate
def same_lord_owns(ctx: Context, a: dict) -> Result:
    """One planet lords a house from `houses_a` and another from `houses_b` (yogakaraka)."""
    ev = []
    for p in GRAHAS7:
        owned = [h for h in range(1, 13) if ctx.lord(h) == p]
        ka = [h for h in owned if h in a["houses_a"] and h != 1]
        kb = [h for h in owned if h in a["houses_b"] and h != 1]
        if ka and kb:
            ev.append(M("{p} lords the {a} and {b}", p=Code(p), a=Join("/", map(ordinal, ka)),
                        b=Join("/", map(ordinal, kb))))
    return bool(ev), ev


@predicate
def parivartana(ctx: Context, a: dict) -> Result:
    """Sign exchange between two house lords, classified Maha / Khala / Dainya."""
    ev = []
    dusthana = {6, 8, 12}
    for h1 in range(1, 13):
        for h2 in range(h1 + 1, 13):
            x, y = ctx.lord(h1), ctx.lord(h2)
            if x == y:
                continue
            if ctx.house(x) == h2 and ctx.house(y) == h1:
                pair = {h1, h2}
                kind = "dainya" if pair & dusthana else ("khala" if 3 in pair else "maha")
                if kind == a["kind"]:
                    ev.append(M("{a} lord {x} and {b} lord {y} exchange signs", a=ordinal(h1), x=Code(x),
                                b=ordinal(h2), y=Code(y)))
    return bool(ev), ev


@predicate
def sign_count(ctx: Context, a: dict) -> Result:
    grp = ctx.group(a.get("of", "grahas7"))
    n = len({ctx.signs[p] for p in grp})
    return n == a["count"], [M("the seven planets occupy {n} signs", n=n) if a.get("of", "grahas7") == "grahas7"
                             else M("{who} occupy {n} signs", who=ctx.label(a["of"]), n=n)]


@predicate
def all_in_modality(ctx: Context, a: dict) -> Result:
    grp = ctx.group(a.get("of", "grahas7"))
    want = {"movable": 0, "fixed": 1, "dual": 2}[a["modality"]]
    ok = all(modality(ctx.signs[p]) == want for p in grp)
    return ok, [M("all seven planets in {m} signs", m=MODALITY[a["modality"]]) if ok
                else M("planets in mixed modalities")]


@predicate
def houses_exactly(ctx: Context, a: dict) -> Result:
    """The group occupies exactly these houses (every listed house has someone, nothing elsewhere)."""
    grp = ctx.group(a.get("of", "grahas7"))
    hs = {ctx.house(p) for p in grp}
    want = set(a["houses"])
    ok = hs == want if a.get("all_occupied", True) else hs <= want
    return ok, [M("the seven planets in houses {hs}", hs=", ".join(map(str, sorted(hs))))]


@predicate
def distinct_houses(ctx: Context, a: dict) -> Result:
    """Every planet of the group is in one of `houses`, and they occupy `count` distinct houses."""
    grp = ctx.group(a["of"])
    hs = [ctx.house(p) for p in grp]
    ok = all(h in a["houses"] for h in hs) and len(set(hs)) == a["count"]
    return ok, [M("{who} in houses {hs}", who=Join("/", codes(grp)), hs=", ".join(map(str, sorted(set(hs)))))]


@predicate
def houses_occupied_by(ctx: Context, a: dict) -> Result:
    """At least `min` of `houses` hold a planet from the group (from the Lagna)."""
    grp = ctx.group(a["of"])
    held = sorted({ctx.house(p) for p in grp if ctx.house(p) in a["houses"]})
    return len(held) >= a["min"], [M("{who} in houses {hs}", who=ctx.label(a["of"]),
                                     hs=", ".join(map(str, held)) if held else NONE)]


@predicate
def debilitation_cancelled(ctx: Context, a: dict) -> Result:
    """Neecha bhanga: a debilitated planet whose debilitation-sign lord or exaltation-sign
    lord is in a kendra from the Lagna or the Moon."""
    ev = []
    for p in GRAHAS7:
        if ctx.dignity(p) != "debilitated":
            continue
        deb_lord = SIGN_LORD[ctx.signs[p]]
        ex_lord = SIGN_LORD[EXALTATION[p][0]]
        for who, role in ((deb_lord, M("lord of its debilitation sign")), (ex_lord, M("lord of its exaltation sign"))):
            for ref in ("La", "Mo"):
                if who != p and who != ref and ctx.house(who, ref) in KENDRAS:
                    ev.append(M("{p} debilitated; {who} ({role}) in a kendra from {ref}", p=Code(p), who=Code(who),
                                role=role, ref=ctx.name(ref)))
    return bool(ev), sorted(set(ev))


@predicate
def kartari(ctx: Context, a: dict) -> Result:
    """Point hemmed between a group in the 2nd and 12th from it."""
    ref = a.get("of_point", "La")
    grp = [p for p in ctx.group(a["by"]) if p != ref]
    h2 = [p for p in grp if ctx.house(p, ref) == 2]
    h12 = [p for p in grp if ctx.house(p, ref) == 12]
    return bool(h2 and h12), [M("{who} in the 2nd from {ref}: {a}; in the 12th: {b}", who=ctx.label(a["by"]),
                                ref=ctx.name(ref), a=Join(", ", codes(h2)) if h2 else NONE,
                                b=Join(", ", codes(h12)) if h12 else NONE)]


@predicate
def strong(ctx: Context, a: dict) -> Result:
    """The planet is strong, by YogaOptions.strong_lord."""
    p = _resolve(ctx, a["planet"])
    who = ctx.name(a["planet"])
    if ctx.options.strong_lord == "shadbala":
        if ctx.shadbala_ratio is None:
            raise ValueError('strong_lord="shadbala" needs a context built with the birth data')
        r = ctx.shadbala_ratio[p]
        return r >= 1.0, [M("{p} Shadbala {r:.2f} of its required rupas", p=who, r=r)]
    d = ctx.dignity(p)
    h = ctx.house(p)
    if d == "debilitated":
        return False, [M("{p} debilitated in {s}", p=who, s=sign_name(ctx.signs[p]))]
    if d in ("exalted", "moolatrikona", "own"):
        return True, [M("{p} strong: {d} in {s}", p=who, d=DIGNITY[d], s=sign_name(ctx.signs[p]))]
    if h in KENDRAS or h in TRIKONAS:
        return True, [M("{p} strong: in the {h} house", p=who, h=ordinal(h))]
    return False, [M("{p} not strong: {d} sign, {h} house", p=who, d=DIGNITY[d], h=ordinal(h))]


@predicate
def combust(ctx: Context, a: dict) -> Result:
    """The planet within its combustion orb of the Sun."""
    p = _resolve(ctx, a["planet"])
    if p not in COMBUST_ORB:                     # the Sun itself and the nodes are never combust
        return False, [M("{p} cannot be combust", p=ctx.name(a["planet"]))]
    orb = (COMBUST_ORB_RETRO if ctx.retrograde.get(p) else COMBUST_ORB).get(p, COMBUST_ORB[p])
    sep = abs((ctx.degrees[p] - ctx.degrees["Su"] + 180.0) % 360.0 - 180.0)
    return sep < orb, [M("{p} {sep:.1f} deg from the Sun (combust within {orb:g})", p=ctx.name(a["planet"]),
                         sep=sep, orb=orb)]


@predicate
def joined_or_aspected(ctx: Context, a: dict) -> Result:
    """A planet of the group (other than the planet itself) in its sign or aspecting it."""
    p = _resolve(ctx, a["planet"])
    grp = [q for q in ctx.group(a["by"]) if q != p]
    hits = [q for q in grp if ctx.signs[q] == ctx.signs[p] or ctx.aspects(q, p)]
    return bool(hits), [M("{who} with or aspecting {p}: {hits}", who=ctx.label(a["by"]), p=ctx.name(a["planet"]),
                          hits=Join(", ", codes(hits)) if hits else NONE)]


@predicate
def aspected(ctx: Context, a: dict) -> Result:
    """A planet of the group (other than the point itself) aspects the point (a planet,
    lord:N or house:N); mode "any" (default) or "none"."""
    p = _resolve(ctx, a["point"])
    hits = [q for q in ctx.group(a["by"]) if q != p and ctx.aspects(q, p)]
    ok = bool(hits) if a.get("mode", "any") == "any" else not hits
    return ok, [M("{who} aspecting {p}: {hits}", who=ctx.label(a["by"]), p=ctx.name(a["point"]),
                  hits=Join(", ", codes(hits)) if hits else NONE)]


@predicate
def joined(ctx: Context, a: dict) -> Result:
    """A planet of the group (other than the planet itself) in the same sign as the planet;
    mode "any" (default) or "none"."""
    p = _resolve(ctx, a["planet"])
    hits = [q for q in ctx.group(a["by"]) if q != p and ctx.signs[q] == ctx.signs[p]]
    ok = bool(hits) if a.get("mode", "any") == "any" else not hits
    return ok, [M("{who} with {p}: {hits}", who=ctx.label(a["by"]), p=ctx.name(a["planet"]),
                  hits=Join(", ", codes(hits)) if hits else NONE)]


@predicate
def yoga(ctx: Context, a: dict) -> Result:
    """One of the yoga rules (rules/yogas) holds and is not cancelled."""
    r = next((r for r in load_rules() if r.id == a["id"]), None)
    if r is None:
        raise ValueError(f"unknown yoga {a['id']!r}")
    ok, ev = evaluate(r.when, ctx)
    if ok and r.cancelled_by and evaluate(r.cancelled_by, ctx)[0]:
        return False, [M("{y} cancelled", y=M(r.name))]
    return ok, [M("{y} yoga", y=M(r.name))] + (ev if ok else [])


@predicate
def nature(ctx: Context, a: dict) -> Result:
    """The planet (or lord:N) is a natural benefic or malefic (Moon and Mercury as in Context)."""
    p = _resolve(ctx, a["planet"])
    ben = p in ctx.benefics
    return ben == (a["is"] == "benefic"), [M("{p} a natural benefic", p=ctx.name(a["planet"])) if ben
                                         else M("{p} a natural malefic", p=ctx.name(a["planet"]))]


@predicate
def aspected_count(ctx: Context, a: dict) -> Result:
    """At least `min` of the seven planets (other than the point) aspect the point."""
    p = _resolve(ctx, a["point"])
    hits = [q for q in GRAHAS7 if q != p and q not in a.get("exclude", ()) and ctx.aspects(q, p)]
    return len(hits) >= a["min"], [M("{who} aspecting {p}: {hits}", who=M("planets"), p=ctx.name(a["point"]),
                                     hits=Join(", ", codes(hits)) if hits else NONE)]


@predicate
def exalted_count(ctx: Context, a: dict) -> Result:
    """The number of exalted planets (with moolatrikona: true, also those in moolatrikona)
    is between `min` and `max`."""
    ok_d = ("exalted", "moolatrikona") if a.get("moolatrikona") else ("exalted",)
    hits = [q for q in GRAHAS7 if ctx.dignity(q) in ok_d]
    n = len(hits)
    return a.get("min", 0) <= n <= a.get("max", 9), [M("exalted: {hits}", hits=Join(", ", codes(hits)) if hits else NONE)
                                                      if not a.get("moolatrikona") else
                                                      M("exalted or moolatrikona: {hits}", hits=Join(", ", codes(hits)) if hits else NONE)]


DIGBALA_HOUSE = {"Ju": 1, "Me": 1, "Mo": 4, "Ve": 4, "Sa": 7, "Su": 10, "Ma": 10}


PERIOD_WORDS = {"MD": lambda p: M("Mahadasha of {p}", p=p), "AD": lambda p: M("Antardasha of {p}", p=p),
                "PD": lambda p: M("Pratyantardasha of {p}", p=p), "SD": lambda p: M("Sookshma dasha of {p}", p=p),
                "PRD": lambda p: M("Prana dasha of {p}", p=p)}


@predicate
def period_is(ctx: Context, a: dict) -> Result:
    """The running Mahadasha (md), Antardasha (ad), Pratyantardasha (pd), Sookshma (sd)
    and/or Prana (prd) lord is one of the given planets."""
    ok, ev = True, []
    for key, lvl in (("md", "MD"), ("ad", "AD"), ("pd", "PD"), ("sd", "SD"), ("prd", "PRD")):
        if key in a:
            want = a[key] if isinstance(a[key], list) else [a[key]]
            have = ctx.period.get(lvl)
            ok &= have in want
            ev.append(PERIOD_WORDS[lvl](Code(have)))
    if "md_no" in a:                    # the Mahadasha's place in the order from the one at birth (1)
        no = ctx.period.get("MD_NO")
        ok &= no in (a["md_no"] if isinstance(a["md_no"], list) else [a["md_no"]])
        ev.append(M("Mahadasha number {n} from birth", n=no))
    return ok, ev


@predicate
def retrograde(ctx: Context, a: dict) -> Result:
    """The planet is retrograde (the nodes always are and are not counted)."""
    p = _resolve(ctx, a["planet"])
    r = p not in ("Ra", "Ke") and ctx.retrograde.get(p, False)
    return r, [M("{p} retrograde", p=ctx.name(a["planet"])) if r else M("{p} direct", p=ctx.name(a["planet"]))]


@predicate
def natural_relation(ctx: Context, a: dict) -> Result:
    """Planet a's natural (permanent) relationship to planet b: friend, neutral or enemy
    (BPHS 3.55; the nodes: friends Venus and Saturn, enemies Sun, Moon, Mars)."""
    from .avasthas import natural_relation as rel
    x, y = _resolve(ctx, a["a"]), _resolve(ctx, a["b"])
    word = {1: "friend", 0: "neutral", -1: "enemy"}[rel(x, y)] if x != y else "self"
    want = a["is"] if isinstance(a["is"], list) else [a["is"]]
    said = {"friend": lambda: M("{a} a natural friend of {b}", a=ctx.name(a["a"]), b=ctx.name(a["b"])),
            "enemy": lambda: M("{a} a natural enemy of {b}", a=ctx.name(a["a"]), b=ctx.name(a["b"])),
            "neutral": lambda: M("{a} neutral to {b}", a=ctx.name(a["a"]), b=ctx.name(a["b"])),
            "self": lambda: M("{a} is also {b}", a=ctx.name(a["a"]), b=ctx.name(a["b"]))}[word]
    return word in want, [said()]


@predicate
def moon_elongation(ctx: Context, a: dict) -> Result:
    """The Moon's distance ahead of the Sun in degrees, from `min` (inclusive) to `max`
    (12 deg a tithi: 0-120 the 1st to 10th of the bright half, 120-240 the 11th of the
    bright half to the 5th of the dark half, 240-360 the rest)."""
    e = (ctx.degrees["Mo"] - ctx.degrees["Su"]) % 360.0
    return a.get("min", 0) <= e < a.get("max", 360), [M("the Moon {d} deg ahead of the Sun", d=round(e))]


@predicate
def same_sign_count(ctx: Context, a: dict) -> Result:
    """At least `min` planets of the group (default the seven) together in one sign."""
    grp = ctx.group(a.get("of", "grahas7"))
    best = max(({ctx.signs[q] for q in grp}), key=lambda sg: sum(ctx.signs[q] == sg for q in grp))
    there = [q for q in grp if ctx.signs[q] == best]
    return len(there) >= a["min"], [M("together in {s}: {hits}", s=sign_name(best), hits=Join(", ", codes(there)))]


@predicate
def count_planets(ctx: Context, a: dict) -> Result:
    """Count the planets of a group (default the seven) that pass every given test, and
    require `min` (default 1) to `max` of them. Tests: houses, not_houses (from the
    Lagna), dignities, retrograde, not_combust, digbala (in the house of full
    directional strength, whole sign), aspects (the planet aspects this point)."""
    out = []
    for q in ctx.group(a.get("of", "grahas7")):
        if "houses" in a and ctx.house(q) not in a["houses"]:
            continue
        if "not_houses" in a and ctx.house(q) in a["not_houses"]:
            continue
        if "dignities" in a and ctx.dignity(q) not in a["dignities"]:
            continue
        if a.get("retrograde") and not ctx.retrograde.get(q):
            continue
        if a.get("not_combust") and combust(ctx, {"planet": q})[0]:
            continue
        if a.get("digbala") and ctx.house(q) != DIGBALA_HOUSE.get(q):
            continue
        if "aspects" in a and (q == _resolve(ctx, a["aspects"]) or not ctx.aspects(q, a["aspects"])):
            continue
        out.append(q)
    ok = a.get("min", 1) <= len(out) <= a.get("max", 99)
    return ok, [M("planets that qualify: {hits}", hits=Join(", ", codes(out)) if out else NONE)]


@predicate
def in_nakshatra(ctx: Context, a: dict) -> Result:
    """Point in one of `nakshatras` (0 = Ashvini .. 26 = Revati)."""
    p = a["point"]
    lon = ctx.degrees[_resolve(ctx, p)] if p != "La" else (ctx.lagna_degree or ctx.lagna * 30 + 15.0)
    n = int(lon // (360.0 / 27)) % 27
    return n in a["nakshatras"], [M("{p} in nakshatra {n}", p=ctx.name(p), n=n + 1)]


@predicate
def day_birth(ctx: Context, a: dict) -> Result:
    """Born by day: the Sun above the horizon, taken as the Sun in the half of the
    ecliptic from the descendant to the ascendant (houses 7 to 12 by degree).
    `is: false` asks for a night birth."""
    asc = ctx.lagna_degree if ctx.lagna_degree is not None else ctx.lagna * 30 + 15.0
    day = (ctx.degrees["Su"] - asc) % 360.0 > 180.0
    want = a.get("is", True)
    return day == want, [M("born by day") if day else M("born by night")]


@predicate
def in_navamsa(ctx: Context, a: dict) -> Result:
    """Point's Navamsa sign in `signs`, or a sign ruled by `of` (a planet or list), or
    (own: true) a sign of its own."""
    p = a["point"]
    nv = ctx.navamsa(p)
    if "signs" in a:
        ok = nv in a["signs"]
    elif a.get("own"):
        ok = SIGN_LORD[nv] == _resolve(ctx, p)
    else:
        lords = a["of"] if isinstance(a["of"], list) else [a["of"]]
        ok = SIGN_LORD[nv] in [_resolve(ctx, q) for q in lords]
    return ok, [M("{p} in the Navamsa of {s}", p=ctx.name(p), s=sign_name(nv))]


@predicate
def vargottama(ctx: Context, a: dict) -> Result:
    """Point in the same sign in the Rasi and the Navamsa."""
    p = a["point"]
    ok = ctx.navamsa(p) == ctx.sign_of(p)
    return ok, [M("{p} vargottama", p=ctx.name(p)) if ok else M("{p} not vargottama", p=ctx.name(p))]


SIGNS_OF_MODALITY = {"movable": (0, 3, 6, 9), "fixed": (1, 4, 7, 10), "dual": (2, 5, 8, 11)}


@predicate
def in_sign(ctx: Context, a: dict) -> Result:
    """The point (a planet, La, lord:N, house:N) is in one of `signs` (0 = Aries) or of a
    `modality` (movable, fixed, dual)."""
    sg = ctx.sign_of(a["point"])
    ok = sg in (a["signs"] if "signs" in a else SIGNS_OF_MODALITY[a["modality"]])
    return ok, [M("{p} in {s}", p=ctx.name(a["point"]), s=sign_name(sg))]


@predicate
def option(ctx: Context, a: dict) -> Result:
    """A YogaOptions setting has the given value (for school variants inside a rule)."""
    (name, value), = a.items()
    return getattr(ctx.options, name) == value, []


# ------------------------------------------------------------------- evaluator

def evaluate(cond, ctx: Context) -> Result:
    if not isinstance(cond, dict) or len(cond) != 1:
        raise ValueError(f"Bad condition: {cond!r}")
    (key, val), = cond.items()
    if key == "all":
        ev, ok = [], True
        for c in val:
            r, e = evaluate(c, ctx)
            ok &= r
            ev += e
        return ok, ev
    if key == "any":
        hits, misses, ok = [], [], False
        for c in val:
            r, e = evaluate(c, ctx)
            if r:
                ok = True
                hits += e
            else:
                misses += e
        return ok, hits if ok else misses        # when nothing holds, say why
    if key == "not":
        r, e = evaluate(val, ctx)
        return not r, [M("not: {x}", x=x) for x in e]
    if key not in PREDICATES:
        raise ValueError(f"Unknown predicate {key!r}")
    return PREDICATES[key](ctx, val or {})


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    group: str
    summary: str
    when: dict
    source: dict
    status: str = "draft"
    notes: str = ""
    cancelled_by: dict | None = None


@dataclass
class YogaResult:
    id: str
    name: str
    group: str
    present: bool
    cancelled: bool
    evidence: list[str] = field(default_factory=list)
    summary: str = ""
    source: dict = field(default_factory=dict)
    status: str = "draft"


def load_rules(folder: Path | None = None) -> list[Rule]:
    """Load every rule file in `folder` (default: the packaged rules, cached)."""
    if folder is None:
        return list(_default_rules())
    return _load(folder)


@lru_cache(maxsize=1)
def _default_rules() -> tuple[Rule, ...]:
    return tuple(_load(RULES_DIR))


def _load(folder: Path) -> list[Rule]:
    rules: list[Rule] = []
    seen: set[str] = set()
    for path in sorted(folder.glob("*.yaml")):
        for raw in yaml.safe_load(path.read_text()) or []:
            r = Rule(**raw)
            if r.id in seen:
                raise ValueError(f"Duplicate yoga id {r.id}")
            seen.add(r.id)
            rules.append(r)
    return rules


def find_yogas(chart_or_ctx: Chart | Context, rules: list[Rule] | None = None,
               include_absent: bool = False, options: YogaOptions | None = None,
               birth=None, cfg=None) -> list[YogaResult]:
    ctx = (chart_or_ctx if isinstance(chart_or_ctx, Context)
           else Context.from_chart(chart_or_ctx, options, birth, cfg))
    out = []
    for r in rules or load_rules():
        present, ev = evaluate(r.when, ctx)
        cancelled = False
        if present and r.cancelled_by:
            cancelled, cev = evaluate(r.cancelled_by, ctx)
            if cancelled:
                ev = ev + [M("Cancelled: {x}", x=x) for x in cev]
        if present or include_absent:
            out.append(YogaResult(r.id, M(r.name), r.group, present, cancelled, ev, M(r.summary),
                                  r.source, r.status))
    return out
