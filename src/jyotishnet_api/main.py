# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""FastAPI service exposing Layer 0 (design doc, Implementation: API gateway + calc engine).

Run: uvicorn jyotishnet_api.main:app --reload
"""

from __future__ import annotations

import os
import re
from datetime import date as date_type, datetime
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from jyotishnet_engine.jaimini_jhora import RASI_DASHAS, rasi_dasha
from jyotishnet_engine import (
    Ayanamsa, BirthData, HouseSystem, NodeType, SchoolConfig, SunriseMode,
    boundary_map, build_chart, running, vimshottari, yogini,
    ashtottari,
)
from jyotishnet_engine import __version__
from jyotishnet_engine.constants import MODEL_VARGAS, SHODASHAVARGA
from jyotishnet_engine.i18n import M, localize
from jyotishnet_engine.stability import window_of
from jyotishnet_engine.timeutil import jd_to_datetime, zone_warnings

# Language of the text the engine writes (reading drafts, reasons, facts, yoga
# evidence, rectification reasons, warnings): en, hi (Hindi) or mr (Marathi).
Lang = Query("en", pattern="^(en|hi|mr)$", description="Language of engine text: en, hi or mr")

app = FastAPI(title="JyotishNet API", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in os.environ.get(
        "JYOTISHNET_CORS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)


class ConfigIn(BaseModel):
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    house_system: HouseSystem = HouseSystem.WHOLE_SIGN
    sunrise: SunriseMode = SunriseMode.DISC_CENTER_NO_REFRACTION
    dasha_year_mode: str = Field("solar", pattern="^(solar|fixed)$")
    dasha_year_days: float = 365.25
    node_special_aspects: bool = False
    true_positions: bool = True
    rudramsa_scheme: str = Field("rath", pattern="^(rath|raman)$")
    d108_scheme: str = Field("navamsa", pattern="^(navamsa|rasi)$")
    nadiamsa_scheme: str = Field("chandra_kala", pattern="^(chandra_kala|uniform)$")
    arudha_exceptions: bool = True
    chara_exaltation_adjust: bool = False
    chara_parasara_exaltation_adjust: bool = True
    chara_co_lord_rule: str = Field("jhora", pattern="^(jhora|knrao)$")
    arudha_node_lords: bool = True
    chara_karakas: int | str = Field(8, description='8 (JHora), 7, or "parasara" (BPHS 32 as P. V. R. Narasimha Rao)')

    def to_config(self) -> SchoolConfig:
        if self.chara_karakas not in (7, 8, "parasara"):
            raise HTTPException(422, 'chara_karakas must be 7, 8 or "parasara"')
        return SchoolConfig(**self.model_dump())


class BirthIn(BaseModel):
    local_datetime: datetime = Field(description="Local clock time as recorded, no zone")
    latitude: float = Field(ge=-66, le=66, description="North positive; polar latitudes unsupported")
    longitude: float = Field(ge=-180, le=180, description="East positive")
    tz_name: str = "Asia/Kolkata"
    utc_offset_hours: float | None = None
    altitude_m: float = 0.0
    rating: str | None = Field(None, pattern="^(AA|A|B|C)$",
                               description="Rodden rating of the birth time: AA ±2 min, A ±5, B ±15, C ±30 "
                                           "(the birth-time window for stability scores)")

    def to_birth(self) -> BirthData:
        return BirthData(self.local_datetime.replace(tzinfo=None), self.latitude, self.longitude,
                         self.tz_name, self.utc_offset_hours, self.altitude_m)

    def warnings(self) -> list[str]:
        b = self.to_birth()
        offset = (b.local_datetime - b.utc().replace(tzinfo=None)).total_seconds() / 3600
        return zone_warnings(b.local_datetime, b.latitude, b.longitude, offset)


class ChartRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    vargas: list[int] = Field(default_factory=lambda: list(SHODASHAVARGA))


class DashaRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    system: str = Field("vimshottari", pattern="^(vimshottari|ashtottari|yogini|chara|" + "|".join(RASI_DASHAS) + ")$")
    levels: int = Field(3, ge=1, le=3)
    at: datetime | None = Field(None, description="UTC moment for the running-period lookup")


class AshtakavargaRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    variant: str = Field("pvr", pattern="^(bphs|pvr)$")
    occupancy: str = Field("grahas7", pattern="^(grahas7|grahas9|all)$")
    virgo_multiplier: int = Field(5, ge=5, le=6)


class BoundaryRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    window_min: float = Field(60.0, gt=0, le=120)
    step_s: float = Field(10.0, ge=1, le=30)
    vargas: list[int] = Field(default_factory=lambda: list(MODEL_VARGAS))


def _iso(jd: float) -> str:
    return jd_to_datetime(jd).isoformat()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.post("/v1/chart")
def chart(req: ChartRequest, lang: str = Lang) -> dict:
    try:
        c = build_chart(req.birth.to_birth(), req.config.to_config(), req.vargas)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    out = c.to_dict()
    out["sunrise_utc"] = _iso(c.sunrise_jd)
    out["warnings"] = localize(req.birth.warnings(), lang)
    return out


class BirthCheck(BaseModel):
    birth: BirthIn


@app.post("/v1/birth/warnings")
def birth_warnings(req: BirthCheck, lang: str = Lang) -> dict:
    """Warnings about the birth record's time zone (India before 1956: war time,
    Bombay and Calcutta city times, local mean time). Never changes a chart."""
    return {"warnings": localize(req.birth.warnings(), lang)}


def _period_json(p, depth: int) -> dict:
    d = {"lord": p.lord, "start": _iso(p.start_jd), "end": _iso(p.end_jd), "level": p.level}
    if p.name:
        d["name"] = p.name
    if depth > 1 and p.children:
        d["children"] = [_period_json(c, depth - 1) for c in p.children]
    return d


@app.post("/v1/dasha")
def dasha(req: DashaRequest) -> dict:
    birth = req.birth.to_birth()
    cfg = req.config.to_config()
    c = build_chart(birth, cfg, [1])
    moon = c.grahas["Mo"].longitude
    if req.system == "vimshottari":
        periods = vimshottari(moon, c.jd_ut, cfg, levels=req.levels)
    elif req.system == "chara":
        from jyotishnet_engine.jaimini import chara_dasha
        periods = chara_dasha(c.lagna.sign, {k: p.sign for k, p in c.grahas.items()},
                              {k: p.longitude for k, p in c.grahas.items()}, c.jd_ut, cfg,
                              levels=min(req.levels, 2))
    elif req.system in RASI_DASHAS:
        periods = rasi_dasha(req.system, c, cfg, levels=min(req.levels, 2))
    elif req.system == "ashtottari":
        periods = ashtottari(moon, c.jd_ut, cfg, levels=req.levels)
    else:
        periods = yogini(moon, c.jd_ut, cfg, levels=min(req.levels, 2))
    out = {"system": req.system, "periods": [_period_json(p, req.levels) for p in periods]}
    if req.system == "ashtottari":
        from jyotishnet_engine.dasha import ashtottari_applicable
        out["applicable"] = ashtottari_applicable(
            c.lagna.sign, {k: p.sign for k, p in c.grahas.items()})
    if req.at:
        from jyotishnet_engine.timeutil import datetime_to_jd
        out["running"] = [{"lord": p.lord, "name": p.name, "level": p.level,
                           "start": _iso(p.start_jd), "end": _iso(p.end_jd)}
                          for p in running(periods, datetime_to_jd(req.at))]
    return out


@app.post("/v1/boundaries")
def boundaries(req: BoundaryRequest) -> dict:
    changes, segments = boundary_map(req.birth.to_birth(), req.window_min, req.step_s,
                                     cfg=req.config.to_config(), vargas=req.vargas)
    return {
        "changes": [{"key": c.key, "offset_min": round(c.offset_min, 4), "utc": _iso(c.jd_ut),
                     "before": c.before, "after": c.after} for c in changes],
        "segments": [{"start_min": round(s.start_min, 4), "end_min": round(s.end_min, 4)}
                     for s in segments],
    }


@app.post("/v1/ashtakavarga")
def ashtakavarga_endpoint(req: AshtakavargaRequest) -> dict:
    from dataclasses import asdict
    from jyotishnet_engine.ashtakavarga import ashtakavarga
    c = build_chart(req.birth.to_birth(), req.config.to_config(), [1])
    av = ashtakavarga(c, req.variant, req.virgo_multiplier, req.occupancy)
    out = asdict(av)
    out.pop("prastara")
    return out


@app.post("/v1/shadbala")
def shadbala_endpoint(req: ChartRequest) -> dict:
    from jyotishnet_engine.shadbala import REQUIRED_RUPAS, shadbala
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    c = build_chart(birth, cfg, [1, 2, 3, 7, 9, 12, 30])
    out = {}
    for p, s in shadbala(c, birth, cfg).items():
        out[p] = {
            "sthana": s.sthana, "dig": s.dig, "kala": s.kala, "cheshta": s.cheshta,
            "naisargika": s.naisargika, "drik": s.drik, "total_virupas": s.total,
            "rupas": s.rupas, "required_rupas": REQUIRED_RUPAS[p],
            "cheshta_counted": s.cheshta_counted, "ishta": s.ishta, "kashta": s.kashta,
            "ratio": s.rupas / REQUIRED_RUPAS[p],
        }
    from jyotishnet_engine.shadbala import planetary_wars
    wars = [{"planets": [a, b], "separation_deg": d} for a, b, d in planetary_wars(
        {p: c.grahas[p].longitude for p in ("Ma", "Me", "Ju", "Ve", "Sa")})]
    from jyotishnet_engine.bhavabala import bhava_bala
    houses = [{"house": h.house, "sign": h.sign, "lord": h.lord, "lord_virupas": h.adhipati,
               "dig": h.dig, "drik": h.drik, "total_virupas": h.total, "rupas": h.rupas}
              for h in bhava_bala(c, birth, cfg)]
    from jyotishnet_engine.avasthas import avasthas
    states = {p: {"baladi": a.baladi, "jagradadi": a.jagradadi, "moods": list(a.moods)}
              for p, a in avasthas(c).items()}
    return {"planets": out, "wars": wars, "houses": houses, "avasthas": states}


class PanchangaRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    date: date_type | None = Field(None, description="Local date of the day panchanga "
                                   "(default: the panchanga day of the birth)")


def _element(e) -> dict:
    return {"kind": e.kind, "index": e.index, "name": e.name, "lord": e.lord,
            "end_utc": _iso(e.end_jd), "fraction_left": e.fraction_left}


@app.post("/v1/panchanga")
def panchanga_endpoint(req: PanchangaRequest) -> dict:
    """Birth panchanga (JHora's Key info) and the day panchanga, sunrise to sunrise."""
    from datetime import timedelta, timezone
    from jyotishnet_engine.panchanga import WEEKDAYS, birth_panchanga, day_panchanga
    from jyotishnet_engine.timeutil import datetime_to_jd
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    try:
        c = build_chart(birth, cfg, [1])
        b = birth_panchanga(c.jd_ut, birth.latitude, birth.longitude, birth.altitude_m, cfg,
                            c.lagna.sign)
        offset = (birth.local_datetime - birth.utc().replace(tzinfo=None)).total_seconds() / 3600
        if req.date is None:
            jd = c.jd_ut
        else:       # local noon of that date, at the birth place's offset
            noon = datetime(req.date.year, req.date.month, req.date.day, 12) - timedelta(hours=offset)
            jd = datetime_to_jd(noon.replace(tzinfo=timezone.utc))
        d = day_panchanga(jd, birth.latitude, birth.longitude, birth.altitude_m, cfg)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    span = lambda ab: [_iso(ab[0]), _iso(ab[1])]  # noqa: E731
    return {
        "utc_offset_hours": offset,
        "birth": {
            "samvatsara": b.samvatsara, "masa": b.masa, "weekday": WEEKDAYS[b.weekday],
            "tithi": _element(b.tithi), "nakshatra": _element(b.nakshatra),
            "yoga": _element(b.yoga), "karana": _element(b.karana), "hora_lord": b.hora_lord,
            "sunrise_utc": _iso(b.sunrise), "sunset_utc": _iso(b.sunset),
            "janma_ghatis": b.janma_ghatis,
        },
        "day": {
            "sunrise_utc": _iso(d.sunrise), "sunset_utc": _iso(d.sunset),
            "next_sunrise_utc": _iso(d.next_sunrise), "weekday": WEEKDAYS[d.weekday],
            "tithis": [_element(e) for e in d.tithis],
            "nakshatras": [_element(e) for e in d.nakshatras],
            "yogas": [_element(e) for e in d.yogas],
            "karanas": [_element(e) for e in d.karanas],
            "rahu_kala": span(d.rahu_kala), "gulika_kala": span(d.gulika_kala),
            "yamaganda": span(d.yamaganda),
            "durmuhurta": [span(x) for x in d.durmuhurta], "varjya": [span(x) for x in d.varjya],
            "moonrise_utc": _iso(d.moonrise) if d.moonrise else None,
            "moonset_utc": _iso(d.moonset) if d.moonset else None,
            "moon_sign": d.moon_sign,
            "moon_sign_end_utc": _iso(d.moon_sign_end) if d.moon_sign_end else None,
        },
    }


class TransitRequest(BaseModel):
    birth: BirthIn
    transit: BirthIn = Field(description="The transit moment (usually at the birth place)")
    config: ConfigIn = ConfigIn()
    years: float = Field(100.0, ge=1, le=150, description="Saturn spells from birth for this long")


@app.post("/v1/transits")
def transits_endpoint(req: TransitRequest) -> dict:
    """Gochara of the nine grahas against the natal chart (houses from the natal Moon,
    vedha, tara, murthi, Ashtakavarga and kakshya), Saturn's phase (Sade Sati,
    Kantaka, Ashtama) and its spells over the given years from birth."""
    from dataclasses import asdict as _asdict

    from jyotishnet_engine.transits import gochara, sade_sati_phase, saturn_spells
    cfg = req.config.to_config()
    try:
        natal = build_chart(req.birth.to_birth(), cfg, [1])
        tr = build_chart(req.transit.to_birth(), cfg, [1])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    moon_sign = natal.grahas["Mo"].sign
    spells = saturn_spells(moon_sign, natal.jd_ut, natal.jd_ut + req.years * 365.25, cfg)
    return {
        "planets": {p: _asdict(t) for p, t in gochara(natal, tr, cfg).items()},
        "saturn_phase": sade_sati_phase(tr.grahas["Sa"].sign, moon_sign),
        "saturn_spells": [{"phase": s.phase, "start": _iso(s.start_jd), "end": _iso(s.end_jd)}
                          for s in spells],
    }


class AvasthaRequest(ChartRequest):
    compound: bool = Field(False, description="Jagradadi by compound (natural + temporal) "
                                              "relationship instead of natural (JHora's default)")


@app.post("/v1/avasthas")
def avasthas_endpoint(req: AvasthaRequest) -> dict:
    from jyotishnet_engine.avasthas import avasthas
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    c = build_chart(birth, cfg, [1])
    return {"planets": {p: {"baladi": a.baladi, "jagradadi": a.jagradadi, "moods": list(a.moods)}
                        for p, a in avasthas(c, req.compound).items()}}


class VimshopakaRequest(ChartRequest):
    saptavarga_weights: str = Field("bphs", pattern="^(bphs|jhora)$",
                                    description="bphs (D7 2.5, D9 4.5, D12 2, D30 1) or jhora "
                                                "(D7 1, D9 2.5, D12 4.5, D30 2)")


@app.post("/v1/vimshopaka")
def vimshopaka_endpoint(req: VimshopakaRequest) -> dict:
    """Vimshopaka bala (points out of 20) in the Shad-, Sapta-, Dasha- and
    Shodashavarga schemes, for the nine grahas."""
    from jyotishnet_engine.vimshopaka import SCHEMES, VimshopakaOptions, scheme_weights, vimshopaka
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    opts = VimshopakaOptions(saptavarga_weights=req.saptavarga_weights)
    c = build_chart(birth, cfg, [1])
    return {"planets": vimshopaka(c, cfg, opts),
            "weights": {s: {f"D{n}": w for n, w in scheme_weights(s, opts).items()} for s in SCHEMES}}


class YogaRequest(ChartRequest):
    include_absent: bool = False
    strong_lord: str = Field("dignity", pattern="^(dignity|shadbala)$",
                             description="What makes a planet strong (Lakshmi, Kahala)")
    gajakesari: str = Field("bphs", pattern="^(bphs|phaladeepika)$")


@app.post("/v1/yogas")
def yogas_endpoint(req: YogaRequest, lang: str = Lang) -> dict:
    from dataclasses import asdict
    from jyotishnet_engine.yogas import YogaOptions, find_yogas
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    c = build_chart(birth, cfg, [1])
    ys = find_yogas(c, include_absent=req.include_absent,
                    options=YogaOptions(req.strong_lord, req.gajakesari), birth=birth, cfg=cfg)
    return localize({
        "yogas": [asdict(y) for y in ys],
        "note": M("Rules are drafts pending expert review; see each rule's source and status."),
    }, lang)


class StabilityRequest(ChartRequest):
    window_min: float | None = Field(None, gt=0, le=60,
                                     description="Minutes either side; default from birth.rating "
                                                 "(AA 2, A 5, B 15, C 30; unrated as C)")
    yogas: bool = True
    strong_lord: str = Field("dignity", pattern="^(dignity|shadbala)$")
    gajakesari: str = Field("bphs", pattern="^(bphs|phaladeepika)$")


@app.post("/v1/stability")
def stability_endpoint(req: StabilityRequest) -> dict:
    """Birth-time stability (M6): each conclusion at the recorded time, counted over 16
    charts spread across the rating's window ("D9 Lagna 9/16")."""
    from jyotishnet_engine.stability import chart_stability, unstable_count
    from jyotishnet_engine.yogas import YogaOptions
    window = window_of(req.birth.rating, req.window_min)
    try:
        st = chart_stability(req.birth.to_birth(), window, req.config.to_config(), req.vargas,
                             req.yogas, YogaOptions(req.strong_lord, req.gajakesari))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"rating": req.birth.rating, **st, "unstable": unstable_count(st)}


# ------------------------------------------------------------------ rectification helpers

class EventIn(BaseModel):
    type: str
    date: date_type


class BtrRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    events: list[EventIn] = Field(default_factory=list, max_length=20)
    rule_set: Literal["classical", "modern"] = Field(
        "classical", description="classical: cited BPHS and Phaladeepika rules; modern: the R1 linking rules")


class BtrCurveRequest(BtrRequest):
    window_min: float = Field(30.0, gt=0, le=120)
    step_s: int = Field(30, ge=10, le=600)
    shuffles: int = Field(200, ge=0, le=2000, description="Sets of random event dates for the significance test (0 = skip)")


class BtrVargaRequest(BtrRequest):
    window_min: float | None = Field(None, gt=0, le=120,
                                     description="Minutes either side; default from birth.rating (unrated as C, 30)")
    shuffles: int = Field(200, ge=0, le=2000, description="Sets of random event dates per varga (0 = skip)")


class BtrIndicativeRequest(BtrRequest):
    min_age_years: float = Field(16.0, ge=0, le=90, description="List periods from this age (default 16)")


def _events(req: BtrRequest) -> list[tuple[str, date_type]]:
    from jyotishnet_engine.btr import event_rules
    rules = event_rules()
    bad = [e.type for e in req.events if e.type not in rules]
    if bad:
        raise HTTPException(422, f"Unknown event type(s): {', '.join(bad)}. Known: {', '.join(rules)}")
    return [(e.type, e.date) for e in req.events]


@app.get("/v1/dasha/systems")
def dasha_systems() -> dict:
    """Dasha systems of /v1/dasha; the Jaimini rasi dashas follow JHora 8.0's defaults."""
    return {"graha": ["vimshottari", "ashtottari", "yogini"],
            "rasi": [{"id": "chara", "label": "Chara (K. N. Rao)"}]
            + [{"id": k, "label": v[1]} for k, v in RASI_DASHAS.items()]}


@app.get("/v1/btr/events")
def btr_event_types() -> dict:
    """Event types the rectification helpers understand."""
    from dataclasses import asdict
    from jyotishnet_engine.btr import classical_rules, event_rules
    cr = classical_rules()
    return {"events": [{**asdict(r), "classical": asdict(cr[r.id])} for r in event_rules().values()]}


@app.post("/v1/btr/check")
def btr_check(req: BtrRequest, lang: str = Lang) -> dict:
    """Event check table for the birth time given."""
    from dataclasses import asdict
    from jyotishnet_engine.btr import check_events
    return localize({"checks": [asdict(c) for c in check_events(req.birth.to_birth(), _events(req),
                                                                req.config.to_config(), rule_set=req.rule_set)]},
                    lang)


@app.post("/v1/btr/curve")
def btr_curve(req: BtrCurveRequest) -> dict:
    """Total event score for candidate birth times around the recorded one."""
    from jyotishnet_engine.btr import fit_curve
    if not req.events:
        return {"rule_set": req.rule_set, "points": [], "best": None, "helps_decide": [], "max_score": 0,
                "significance": None}
    return fit_curve(req.birth.to_birth(), _events(req), req.window_min, req.step_s,
                     req.config.to_config(), req.shuffles, req.rule_set)


@app.post("/v1/btr/vargas")
def btr_vargas(req: BtrVargaRequest) -> dict:
    """For each varga, the Lagna signs it takes across the birth-time window and which
    of them the life events support (engine/varga_fit.py), with a significance test."""
    from jyotishnet_engine.varga_fit import varga_fit
    return varga_fit(req.birth.to_birth(), _events(req) if req.events else [],
                     window_of(req.birth.rating, req.window_min), req.config.to_config(),
                     shuffles=req.shuffles)


@app.post("/v1/btr/indicative")
def btr_indicative(req: BtrIndicativeRequest, lang: str = Lang) -> dict:
    """Antardashas that point to marriage, children, career or relocation (see
    btr.indicative_periods for each rule set). Death and illness are never offered."""
    from jyotishnet_engine.btr import indicative_periods
    out = indicative_periods(req.birth.to_birth(), req.config.to_config(), rule_set=req.rule_set,
                             min_age_years=req.min_age_years)
    return localize({"min_age_years": req.min_age_years, "periods": {
        k: [{**{x: v for x, v in r.items() if not x.endswith("_jd")}, "start": _iso(r["start_jd"]),
             "end": _iso(r["end_jd"])} for r in rows] for k, rows in out.items()}}, lang)


# ------------------------------------------------------------------ readings (M3.4)

class SavedBirthRef(BaseModel):
    local_datetime: str
    latitude: float
    longitude: float
    utc_offset_hours: float | None = None


class ReadingRequest(BaseModel):
    birth: BirthIn
    config: ConfigIn = ConfigIn()
    topic: str
    date: date_type | None = Field(None, description="Local date for the current-period scope "
                                   "(running Vimshottari periods); omit for the natal promise only")
    stability_min: float | None = Field(None, ge=0, le=60,
                                        description="Birth-time window in minutes either side: each factor "
                                                    "is counted over 16 charts across it (0: off). Default: "
                                                    "from birth.rating (unrated as C, ±30)")
    limit: int = Field(12, ge=1, le=30)


@app.get("/v1/reading/topics")
def reading_topics() -> dict:
    from jyotishnet_engine.readings import topics
    return {"topics": [{"id": t.id, "name": t.name, "group": t.group, "houses": list(t.houses),
                        "karaka": t.karaka, "varga": t.varga, "technical_only": t.technical_only,
                        "theme": t.theme or t.name[0].lower() + t.name[1:],
                        "labels": {d: t.label(d) for d in ("supports", "obstructs", "mixed")}}
                       for t in topics().values()]}


@app.post("/v1/reading")
def reading_endpoint(req: ReadingRequest, lang: str = Lang) -> dict:
    """Ranked factors for a topic and a short draft whose every sentence cites engine
    facts, checked by the verifier and the safety filter (design doc, Layer 4)."""
    from jyotishnet_engine.readings import reading, utc_date_of
    birth = req.birth.to_birth()
    try:
        window = req.stability_min if req.stability_min is not None else window_of(req.birth.rating)
        r = reading(birth, req.topic, utc_date_of(birth, req.date) if req.date else None,
                    req.config.to_config(), window, req.limit)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    out = r.to_dict()
    out["note"] = M("Rules are drafts pending expert review; wording is traditional interpretation.")
    return localize(out, lang)


# ------------------------------------------------------------- classical verses (pilot)

class ClassicalRequest(ChartRequest):
    astrologer: bool = Field(False, description="Also list sensitive and check-only results "
                                                 "(never: the sex of a child, not listed at all)")


@app.post("/v1/classical")
def classical_endpoint(req: ClassicalRequest) -> dict:
    """BPHS verse cards (lords in houses) that hold for the chart, with the results a
    reading may use and, when the private corpus is on this computer, the verses."""
    from jyotishnet_engine import classical
    from jyotishnet_engine.readings import topics
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    ms = classical.match_all(build_chart(birth, cfg, [1]))
    data = classical.load()
    names = {t.id: t.name for t in topics().values()}
    for f in classical.rule_files("chart"):
        names = classical.load(f).get("topic_names", {}) | names
    out = []
    for m in ms:
        d = m.to_dict()
        d["title"] = classical.card_title(m)
        d.setdefault("book", "BPHS 24")
        d["results"] = [r for r in d["results"] if r["handling"] == "show"
                        or (req.astrologer and r["handling"] in ("sensitive", "check_only"))]
        d["verse"] = classical.verse_text(m.refs)
        out.append(d)
    return {"source": data["source"], "status": data["status"], "principles": data.get("principles", []),
            "matches": out, "used": classical.for_reading(ms),
            "corpus": any(d["verse"] for d in out),
            "technical_topics": sorted(t.id for t in topics().values() if t.technical_only),
            "topic_names": names,
            "llm": _llm_public()}


def _llm_public() -> dict:
    from jyotishnet_engine.classical_writer import llm_public
    return llm_public()


def _llm_write(fn, *args, **kw) -> tuple[dict, str]:
    """Call a classical_writer write function with the configured model (JYOTISHNET_LLM_URL,
    _MODEL, _KEY, _TIMEOUT); a refusal or an unreachable server becomes an HTTP error
    that says which."""
    from jyotishnet_engine.classical_writer import LLMRefused, llm_settings
    st = llm_settings()
    try:
        return fn(*args, st["url"], timeout=st["timeout"], **kw), st["url"]
    except LLMRefused as e:
        raise HTTPException(502, f"The language model at {st['url']} refused the request ({e}).") from e
    except OSError as e:
        raise HTTPException(503, f"The language model at {st['url']} is not reachable ({e}).") from e


class LlmSettingsIn(BaseModel):
    url: str | None = Field(None, max_length=500, description="OpenAI-compatible base URL, e.g. https://api.openai.com/v1; empty = the default")
    model: str | None = Field(None, max_length=200)
    timeout: float | None = Field(None, ge=10, le=3600)
    key_action: Literal["keep", "set", "clear"] = "keep"
    key: str | None = Field(None, max_length=1000, description="Only with key_action set; never returned")
    remember: bool = Field(True, description="Keep the key between runs (Windows only, encrypted for this user)")


def _llm_settings_out() -> dict:
    from jyotishnet_engine import llm_store
    from jyotishnet_engine.classical_writer import DEFAULT_LLM_URL, DEFAULT_TIMEOUT, ENV
    saved = llm_store.load()
    return {"editable": llm_store.settings_path() is not None,
            "url": saved.get("url"), "model": saved.get("model"), "timeout": saved.get("timeout"),
            "default_url": DEFAULT_LLM_URL, "default_timeout": DEFAULT_TIMEOUT,
            "key": "environment" if os.environ.get(ENV["key"]) else llm_store.key_state(),
            "can_remember": llm_store.DPAPI,
            "locked": [k for k, v in ENV.items() if os.environ.get(v)],
            "active": _llm_public()}


def _settings_request(x_jyotishnet: str | None) -> None:
    """Changing the settings needs the page's own header: another web site cannot send it
    without the browser asking (and refusing) first."""
    from jyotishnet_engine import llm_store
    if x_jyotishnet != "1":
        raise HTTPException(403, "missing X-JyotishNet header")
    if llm_store.settings_path() is None:
        raise HTTPException(409, "The model is set by the environment here (JYOTISHNET_LLM_URL, _MODEL, _KEY); "
                                 "settings can be saved only in the desktop app.")


@app.get("/v1/llm/settings")
def llm_settings_get() -> dict:
    """The model settings, without the key (only whether one is set, and how)."""
    return _llm_settings_out()


@app.put("/v1/llm/settings")
def llm_settings_put(req: LlmSettingsIn, x_jyotishnet: str | None = Header(None)) -> dict:
    from jyotishnet_engine import llm_store
    from jyotishnet_engine.classical_writer import llm_settings
    _settings_request(x_jyotishnet)
    url = (req.url or "").strip() or None
    if url and not re.match(r"^https?://[^\s/]+", url):
        raise HTTPException(422, "The address must start with http:// or https://")
    before = llm_settings()["url"]
    llm_store.save(url, (req.model or "").strip() or None, req.timeout)
    if req.key_action == "set" and (req.key or "").strip():
        llm_store.set_key(req.key.strip(), req.remember)
    elif req.key_action == "clear" or llm_settings()["url"] != before:
        llm_store.set_key(None, False)        # a key is never sent to a server it was not given for
    return _llm_settings_out()


@app.delete("/v1/llm/settings")
def llm_settings_delete(x_jyotishnet: str | None = Header(None)) -> dict:
    from jyotishnet_engine import llm_store
    _settings_request(x_jyotishnet)
    llm_store.reset()
    return _llm_settings_out()


@app.post("/v1/llm/test")
def llm_test() -> dict:
    """Ask the configured server for its models (GET {url}/models): reachable, key accepted,
    and whether the chosen model is among them."""
    from jyotishnet_engine.classical_writer import llm_check
    return llm_check()


class ClassicalReadingRequest(ChartRequest):
    topic: str | None = Field(None, description="Write about one topic only (an id from /v1/reading/topics "
                                                "or a card topic such as wellbeing); default: all")


@app.post("/v1/classical/reading")
def classical_reading_endpoint(req: ClassicalReadingRequest) -> dict:
    """A reading written by the configured LLM (JYOTISHNET_LLM_URL, an OpenAI-compatible
    server; JYOTISHNET_LLM_MODEL and JYOTISHNET_LLM_KEY for a hosted one) from the matched
    results only (only the chosen topic's, all under it), with the checker's report."""
    from jyotishnet_engine import classical
    from jyotishnet_engine.classical_writer import write
    birth, cfg = req.birth.to_birth(), req.config.to_config()
    used = classical.for_reading(classical.match_all(build_chart(birth, cfg, [1])))
    if req.topic:
        used = [u for u in used if req.topic in u["topics"]]
    if not used:
        return {"text": "", "check": {"sentences": 0, "problems": [], "cited": [], "coverage": 1.0, "uncited": []},
                "meta": {"seconds": 0}, "endpoint": _llm_public()["endpoint"], "empty": True}
    w, url = _llm_write(write, used, topic=req.topic)
    return {"text": w["text"], "check": w["check"], "meta": w["meta"], "endpoint": url, "empty": False}


class ClassicalPeriodRequest(ChartRequest):
    on: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$",
                           description="The date (YYYY-MM-DD, noon UT) whose running Vimshottari periods to read; default today")
    astrologer: bool = Field(False, description="Also list sensitive and check-only results")
    topic: str | None = Field(None, description="Reading: one topic only")
    depth: int = Field(3, ge=2, le=5, description="Periods down to: 2 Antardasha, 3 Pratyantardasha, "
                                                   "4 Sookshma, 5 Prana (BPHS 61-63)")
    at: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$",
                           description="The moment (UT) instead of noon of `on`: Sookshma and Prana periods last days or hours")


def _period_matches(req: ClassicalPeriodRequest):
    import datetime as dt
    import swisseph as swe
    from jyotishnet_engine import classical
    cfg = req.config.to_config()
    try:
        chart = build_chart(req.birth.to_birth(), cfg, [1])
        day = dt.date.fromisoformat(req.on) if req.on else dt.date.today()
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    jd = swe.julday(day.year, day.month, day.day, 12.0)
    if req.at:
        t = dt.datetime.fromisoformat(req.at)
        day, jd = t.date(), swe.julday(t.year, t.month, t.day, t.hour + t.minute / 60 + t.second / 3600)
    if jd < chart.jd_ut:
        raise HTTPException(422, "The date is before the birth.")
    ms = classical.match_period(chart, jd, cfg, req.depth)
    return ms, classical.running_periods(chart, jd, cfg, req.depth), day.isoformat()


def _period_names() -> dict:
    from jyotishnet_engine import classical
    from jyotishnet_engine.readings import topics
    names = {t.id: t.name for t in topics().values()}
    for f in classical.rule_files("period"):
        names = classical.load(f).get("topic_names", {}) | names
    return names


@app.post("/v1/classical/periods")
def classical_periods_endpoint(req: ClassicalPeriodRequest) -> dict:
    """Period verse cards (effects of the running Vimshottari periods, down to `depth`)
    that hold on the date, with the results a reading may use and the verses when the
    private corpus is on this computer."""
    from jyotishnet_engine import classical
    from jyotishnet_engine.readings import topics
    ms, per, day = _period_matches(req)
    out = []
    for m in ms:
        d = m.to_dict()
        d["results"] = [r for r in d["results"] if r["handling"] == "show"
                        or (req.astrologer and r["handling"] in ("sensitive", "check_only"))]
        d["verse"] = classical.verse_text(m.refs)
        out.append(d)
    return {"date": day, "periods": per, "matches": out, "used": classical.for_reading(ms),
            "corpus": any(d["verse"] for d in out), "status": "draft",
            "technical_topics": sorted(t.id for t in topics().values() if t.technical_only),
            "topic_names": _period_names(), "llm": _llm_public()}


@app.post("/v1/classical/periods/reading")
def classical_periods_reading_endpoint(req: ClassicalPeriodRequest) -> dict:
    """The reading of the running periods, written by the local LLM from the matched
    results only and checked (citations, weights, dates, forbidden content)."""
    from jyotishnet_engine import classical
    from jyotishnet_engine.classical_writer import write_periods
    ms, per, _ = _period_matches(req)
    used = classical.for_reading(ms)
    if req.topic:
        used = [u for u in used if req.topic in u["topics"]]
    if not used:
        return {"text": "", "check": {"sentences": 0, "problems": [], "cited": [], "coverage": 1.0, "uncited": []},
                "meta": {"seconds": 0}, "endpoint": _llm_public()["endpoint"], "empty": True, "periods": per}
    w, url = _llm_write(lambda u, p, ep, **kw: write_periods(u, p, ep, _period_names(), **kw), used, per,
                        topic=req.topic)
    return {"text": w["text"], "check": w["check"], "meta": w["meta"], "endpoint": url, "empty": False, "periods": per}


class ClassicalTransitRequest(BaseModel):
    birth: BirthIn
    transit: BirthIn = Field(description="The transit moment (usually at the birth place)")
    config: ConfigIn = ConfigIn()
    astrologer: bool = Field(False, description="Also list sensitive and check-only results")
    timing: str = Field("verse25", pattern="^(verse25|whole_stay)$",
                        description="verse25: a reading keeps a planet while it acts or will act in "
                                    "its sign (Phaladeepika 26.25); whole_stay: all")
    include_moon: bool = False


def _transit_matches(req: ClassicalTransitRequest):
    from jyotishnet_engine import classical_transits as ct
    cfg = req.config.to_config()
    try:
        natal = build_chart(req.birth.to_birth(), cfg, [1])
        tr = build_chart(req.transit.to_birth(), cfg, [1])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    date = req.transit.local_datetime.date().isoformat()
    ms = ct.match(natal, tr, cfg)
    return ms, date, ct.for_reading(ms, date, req.include_moon, req.timing)


@app.post("/v1/classical/transits")
def classical_transits_endpoint(req: ClassicalTransitRequest) -> dict:
    """Phaladeepika ch. 26 transit cards for the transit moment: each planet's house
    from the natal Moon, the chapter's rules applied, the results a reading may use,
    and, when the private corpus is on this computer, the verses."""
    from jyotishnet_engine import classical
    from jyotishnet_engine import classical_transits as ct
    from jyotishnet_engine.readings import topics
    ms, date, used = _transit_matches(req)
    data = classical.load(ct.RULES)
    out = []
    for m in ms:
        d = m.to_dict()
        d["results"] = [r for r in d["results"] if r["handling"] == "show"
                        or (req.astrologer and r["handling"] in ("sensitive", "check_only"))]
        d["acting"] = ct.acting(m, date)
        d["verse"] = classical.kapoor_verse(m.refs["kapoor"])
        out.append(d)
    return {"source": data["source"], "status": data["status"], "principles": data.get("principles", []),
            "date": date, "matches": out, "used": used, "corpus": any(d["verse"] for d in out),
            "technical_topics": sorted(t.id for t in topics().values() if t.technical_only),
            "topic_names": {t.id: t.name for t in topics().values()} | data.get("topic_names", {}),
            "llm": _llm_public()}


@app.post("/v1/classical/transits/reading")
def classical_transits_reading_endpoint(req: ClassicalTransitRequest) -> dict:
    """The transit reading for the date, written by the local LLM from the matched
    results only and checked (citations, weights, dates, forbidden content)."""
    from jyotishnet_engine import classical
    from jyotishnet_engine import classical_transits as ct
    from jyotishnet_engine.classical_writer import write_transits
    _, date, used = _transit_matches(req)
    if not used:
        return {"text": "", "check": {"sentences": 0, "problems": [], "cited": [], "coverage": 1.0, "uncited": []},
                "meta": {"seconds": 0}, "endpoint": _llm_public()["endpoint"], "empty": True}
    names = classical.load(ct.RULES).get("topic_names")
    w, url = _llm_write(lambda u, d, ep, **kw: write_transits(u, d, ep, names, **kw), used, date)
    return {"text": w["text"], "check": w["check"], "meta": w["meta"], "endpoint": url, "empty": False}


class FeedbackIn(BaseModel):
    topic: str = Field(min_length=1, max_length=60)
    factor: str = Field(min_length=1, max_length=120)
    verdict: str = Field(pattern="^(accept|reject)$")
    chart_id: int | None = None
    birth: SavedBirthRef | None = None


@app.post("/v1/reading/feedback", status_code=201)
def reading_feedback(req: FeedbackIn) -> dict:
    """Astrologer accept/reject clicks on ranked factors, kept locally as future
    training labels (design doc, Layer 4 #5)."""
    return get_store().add_feedback(req.topic, req.factor, req.verdict, req.chart_id,
                                    req.birth.model_dump() if req.birth else None)


# ------------------------------------------------------------------ saved charts (M3.1)

_store = None


def get_store():
    """The local chart store, opened on first use (tests replace it)."""
    global _store
    if _store is None:
        from jyotishnet_api.store import Store
        _store = Store()
    return _store


class SavedBirth(BaseModel):
    local_datetime: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    utc_offset_hours: float | None = Field(None, ge=-14, le=14)
    tz_name: str | None = None
    altitude_m: float | None = None
    rating: str | None = Field(None, pattern="^(AA|A|B|C)$")


class SavedEvent(BaseModel):
    type: str = Field(min_length=1, max_length=40)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    note: str | None = Field(None, max_length=500)


class ChartIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    birth: SavedBirth
    place: str = Field("", max_length=200)
    events: list[SavedEvent] = Field(default_factory=list)


class ChartPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    birth: SavedBirth | None = None
    place: str | None = Field(None, max_length=200)
    events: list[SavedEvent] | None = None


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


def _dump(m: BaseModel | None):
    return m.model_dump(exclude_none=True) if m is not None else None


@app.get("/v1/charts")
def list_charts(q: str = "") -> dict:
    return {"charts": get_store().list_charts(q)}


@app.post("/v1/charts", status_code=201)
def create_chart(req: ChartIn) -> dict:
    return get_store().create_chart(req.name, _dump(req.birth), req.place,
                                    [_dump(e) for e in req.events])


@app.get("/v1/charts/{chart_id}")
def get_chart(chart_id: int) -> dict:
    c = get_store().get_chart(chart_id)
    if c is None:
        raise HTTPException(404, "No such chart")
    return c


@app.put("/v1/charts/{chart_id}")
def update_chart(chart_id: int, req: ChartPatch) -> dict:
    c = get_store().update_chart(chart_id, name=req.name, birth=_dump(req.birth), place=req.place,
                                 events=None if req.events is None else [_dump(e) for e in req.events])
    if c is None:
        raise HTTPException(404, "No such chart")
    return c


@app.delete("/v1/charts/{chart_id}", status_code=204)
def delete_chart(chart_id: int) -> None:
    if not get_store().delete_chart(chart_id):
        raise HTTPException(404, "No such chart")


@app.post("/v1/charts/{chart_id}/notes", status_code=201)
def add_note(chart_id: int, req: NoteIn) -> dict:
    n = get_store().add_note(chart_id, req.text)
    if n is None:
        raise HTTPException(404, "No such chart")
    return n


@app.put("/v1/notes/{note_id}")
def update_note(note_id: int, req: NoteIn) -> dict:
    n = get_store().update_note(note_id, req.text)
    if n is None:
        raise HTTPException(404, "No such note")
    return n


@app.delete("/v1/notes/{note_id}", status_code=204)
def delete_note(note_id: int) -> None:
    if not get_store().delete_note(note_id):
        raise HTTPException(404, "No such note")
