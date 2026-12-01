# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""School configuration: every convention that differs between traditions.

One SchoolConfig travels with every calculation so results are reproducible
and explainable (design doc, Layer 0 "School config").
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from enum import Enum
import hashlib
import json


class Ayanamsa(str, Enum):
    LAHIRI = "lahiri"
    RAMAN = "raman"
    KP = "kp"
    TRUE_CHITRA = "true_chitra"
    YUKTESHWAR = "yukteshwar"
    FAGAN_BRADLEY = "fagan_bradley"


class NodeType(str, Enum):
    MEAN = "mean"
    TRUE = "true"


class HouseSystem(str, Enum):
    # Decision #1 (user, 1 Dec 2026): whole-sign is the model's default frame; others selectable.
    WHOLE_SIGN = "whole_sign"
    SRIPATI = "sripati"
    PLACIDUS = "placidus"
    KOCH = "koch"
    EQUAL = "equal"
    PORPHYRY = "porphyry"


class SunriseMode(str, Enum):
    # Open decision #2 in the design doc.
    DISC_CENTER_NO_REFRACTION = "disc_center_no_refraction"
    DISC_CENTER_REFRACTION = "disc_center_refraction"
    UPPER_LIMB_REFRACTION = "upper_limb_refraction"


@dataclass(frozen=True)
class SchoolConfig:
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    house_system: HouseSystem = HouseSystem.WHOLE_SIGN
    sunrise: SunriseMode = SunriseMode.DISC_CENTER_NO_REFRACTION
    # Dasha years: "solar" (Sun's sidereal motion; Jagannatha Hora's default) or
    # "fixed" (dasha_year_days per year).
    dasha_year_mode: str = "solar"
    dasha_year_days: float = 365.25
    node_special_aspects: bool = False
    # Chara karakas: 8 (Sun to Rahu; JHora's default), 7 (Sun to Saturn, MK also PK)
    # or "parasara" (7, or 8 when two planets share a degree; P. V. R. Narasimha Rao's
    # reading of BPHS 32, see jaimini.chara_karakas).
    chara_karakas: int | str = 8
    # K. N. Rao Chara dasha: +1 year for an exalted lord, -1 for a debilitated one.
    # JHora 8.0 does not adjust (default); K. N. Rao's books do.
    chara_exaltation_adjust: bool = False
    # Its co-lord of Scorpio/Aquarius: "jhora" (JHora 8.0: occupation, then more grahas
    # with it, then higher degree) or "knrao" (also Jupiter/Mercury/dispositor,
    # exaltation and sign kind before the degree).
    chara_co_lord_rule: str = "jhora"
    # Parashara's Chara dasha: +1/-1 year for an exalted/debilitated lord (JHora 8.0's
    # default); P. V. R. Narasimha Rao's 2014 article makes no adjustment.
    chara_parasara_exaltation_adjust: bool = True
    # Bhava arudhas (JHora defaults): Parashara's exceptions (a pada in the house or
    # its 7th moves to the 10th from there); Rahu/Ketu as lords of Aquarius/Scorpio
    # when stronger than Saturn/Mars.
    arudha_exceptions: bool = True
    arudha_node_lords: bool = True
    # D2 scheme: "uma_shambhu" (Jagannatha Hora's default) or "parashara" (Leo/Cancer).
    hora_scheme: str = "uma_shambhu"
    # D11: "rath" (zodiacal, JHora's default) or "raman" (anti-zodiacal).
    rudramsa_scheme: str = "rath"
    # D108: "navamsa" (navamsa in 12 parts; JHora's setting in the golden set) or
    # "rasi" (the sign in 108 parts).
    d108_scheme: str = "navamsa"
    # D150: "chandra_kala" (JHora's non-uniform nadiamsas) or "uniform" (0.2 deg).
    nadiamsa_scheme: str = "chandra_kala"
    # True (geometric) positions, as Jagannatha Hora and PyJHora use: the JHora
    # golden set matches within 2.2 arc-seconds this way, against 48 with apparent
    # positions (light-time and aberration), the astronomical standard.
    true_positions: bool = True

    def key(self) -> str:
        """Stable hash used for caching results per configuration."""
        payload = json.dumps(asdict(self), sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()[:16]


DEFAULT_CONFIG = SchoolConfig()
