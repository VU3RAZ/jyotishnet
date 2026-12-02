# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Chart graphs for the encoder (design doc: Final specification, Graph schema).

Turns a batch of synthetic records (``jyotishnet_model.synth.DTYPE``) into the
network's inputs, one graph per model varga, vectorised over the batch:

- ``cat``     [B, V, N, 5]  int16    entity, sign, house, nakshatra, pada
- ``cont``    [B, V, N, 20] float32  rotated-longitude Fourier features (12), degree in
                                     sign, retrograde, combust, speed, and for grahas the
                                     elongation from the Sun as Fourier features (4)
- ``dcat``    [B, V, N, 3]  int16    derived: dignity, Baladi, Jagradadi
- ``derived`` [B, V, N, 20] float32  derived: Shadbala parts (7), own BAV bindus,
                                     SAV of the sign, moods (11)
- ``edges``   [B, V, N, N, 10] float16, ``edges[..., i, j, e]`` = edge of type e from
              node i to node j (see EDGE_TYPES)

V = 13 model vargas, N = 25 nodes in this order: the nine grahas (Su..Ke), the four
Lagna-type nodes (La, HL, GL, PP) and the 12 bhavas (houses 1..12). Houses are
whole-sign from each varga's own Lagna (decision #1), and longitudes are rotated so that
varga's Lagna sits at 0 deg ("Zodiac frame"). Graha nodes also carry their elongation
from that varga's Sun (design v2.3, 2 Dec 2026): rules such as the Moon's benefic test
(at least 90 deg from the Sun), Mercury's nature and combustion turn on that angle, and
from Lagna-relative features alone the network judged it only to about +/-10 deg.

There are no separate rashi nodes (design v2.2, 2 Dec 2026): under whole-sign houses
bhava h holds exactly the h-th sign from the Lagna, so a rashi node only repeated its
bhava. Each bhava carries its sign (the sign embedding stands for the sign's element,
modality and ruler, which are functions of it; the ruler is also the lordship edge).

The categorical fields use their last index for "not applicable" (a bhava has no
nakshatra or dignity). Positional fields of a varga come from the varga
longitude (sign x 30 + degree in sign) as Layer 0 recorded it; D1 dignity, Shadbala,
Ashtakavarga and avasthas are the engine's own, repeated in every varga. Dignity in the
other vargas uses the engine's ``dignity`` on the varga longitude.
"""

from __future__ import annotations

import numpy as np

from jyotishnet_engine.constants import (
    GRAHA_DRISHTI, GRAHAS, NAKSHATRA_SPAN, NATURAL_ENEMIES, NATURAL_FRIENDS, SIGN_LORD,
    VIMSHOTTARI_LORDS,
)
from jyotishnet_engine.dignity import dignity as engine_dignity

from .synth import BALADI, DIGNITIES, JAGRADADI, MOODS, POINTS

N_GRAHA, N_LAGNA = 9, 4
G0, L0, B0 = 0, 9, 13                         # first node of each kind
N = B0 + 12                                   # 25
FOURIER_K = (1, 2, 3, 4, 9, 12)
SUN_K = (1, 2)                                # elongation from the Sun (v2.3)
EDGE_TYPES = ("aspect_7th", "aspect_special", "conjunction", "lordship", "occupancy",
              "nakshatra_lord", "parivartana", "natural_relation", "free")
E = len(EDGE_TYPES)
CAT_FIELDS = ("entity", "sign", "house", "nakshatra", "pada")
CAT_SIZES = (N, 13, 13, 28, 5)                # incl. the "not applicable" index
DCAT_FIELDS = ("dignity", "baladi", "jagradadi")
DCAT_SIZES = (len(DIGNITIES) + 1, len(BALADI) + 1, len(JAGRADADI) + 1)
CONT_WIDTH, DERIVED_WIDTH = 2 * len(FOURIER_K) + 4 + 2 * len(SUN_K), 7 + 2 + len(MOODS)
# Mean daily motion, for scaling speed (degrees/day; nodes by magnitude).
MEAN_SPEED = np.array([0.9856, 13.176, 0.524, 0.9856, 0.0831, 0.9856, 0.0335, 0.053, 0.053])

_LORD = np.array([GRAHAS.index(x) for x in SIGN_LORD])                  # sign -> graha
_NAK_LORD = np.array([GRAHAS.index(VIMSHOTTARI_LORDS[i % 9]) for i in range(27)])
# Dignity by graha, sign and whole degree (moolatrikona bounds are whole degrees).
_DIG = np.array([[[DIGNITIES.index(engine_dignity(g, s * 30 + d + 0.5)) for d in range(30)]
                  for s in range(12)] for g in GRAHAS], dtype=np.int16)
_RELATION = np.zeros((9, 9), np.float16)
for _i, _a in enumerate(GRAHAS[:7]):
    for _j, _b in enumerate(GRAHAS[:7]):
        _RELATION[_i, _j] = (_b in NATURAL_FRIENDS[_a]) - (_b in NATURAL_ENEMIES[_a])
# Aspect offsets in signs (house n = n - 1 signs on), 7th apart from the special ones.
_SPECIAL = [[d - 1 for d in GRAHA_DRISHTI[g] if d != 7] for g in GRAHAS]


def featurize(records: np.ndarray, with_derived: bool = True) -> dict[str, np.ndarray]:
    """Graph tensors for a batch of records (see the module docstring)."""
    rec = np.atleast_1d(records)
    B, V = len(rec), rec["vsign"].shape[1]
    P = len(POINTS)
    sign_p = rec["vsign"].astype(np.int64)                         # [B, V, P]
    deg_p = rec["vdeg"].astype(np.float64)
    lon_p = sign_p * 30.0 + deg_p
    lagna_sign = sign_p[:, :, L0]                                  # [B, V]
    lagna_lon = lon_p[:, :, L0]

    nodes = np.arange(N)
    # Sign of every node: points their own, bhava h the h-th sign from the Lagna.
    sign = np.empty((B, V, N), np.int64)
    sign[:, :, :P] = sign_p
    sign[:, :, B0:] = (lagna_sign[..., None] + np.arange(12)) % 12
    house = (sign - lagna_sign[..., None]) % 12
    # Rotated longitude: points exact, bhavas at the middle of their sign.
    rot = np.empty((B, V, N))
    rot[:, :, :P] = (lon_p - lagna_lon[..., None]) % 360.0
    rot[:, :, P:] = (sign[:, :, P:] * 30.0 + 15.0 - lagna_lon[..., None]) % 360.0

    cat = np.empty((B, V, N, len(CAT_FIELDS)), np.int16)
    cat[..., 0] = nodes
    cat[..., 1] = sign
    cat[..., 2] = house
    nak = np.minimum((lon_p // NAKSHATRA_SPAN).astype(np.int64), 26)
    pada = np.minimum(((lon_p % NAKSHATRA_SPAN) / NAKSHATRA_SPAN * 4).astype(np.int64), 3)
    cat[..., 3], cat[..., 4] = 27, 4
    cat[:, :, :P, 3], cat[:, :, :P, 4] = nak, pada

    rad = np.deg2rad(rot)[..., None] * np.array(FOURIER_K)
    cont = np.zeros((B, V, N, CONT_WIDTH), np.float32)
    k = len(FOURIER_K)
    cont[..., :k], cont[..., k:2 * k] = np.sin(rad), np.cos(rad)
    cont[:, :, :P, 2 * k] = deg_p / 30.0
    cont[:, :, :N_GRAHA, 2 * k + 1] = rec["retrograde"][:, None, :]
    cont[:, :, :N_GRAHA, 2 * k + 2] = rec["combust"][:, None, :]
    cont[:, :, :N_GRAHA, 2 * k + 3] = (np.abs(rec["speed"]) / MEAN_SPEED)[:, None, :]
    # Elongation from the Sun in the same varga (the Sun's own is 0).
    elong = np.deg2rad(lon_p[:, :, :N_GRAHA] - lon_p[:, :, :1])[..., None] * np.array(SUN_K)
    ks, s0 = len(SUN_K), 2 * k + 4
    cont[:, :, :N_GRAHA, s0:s0 + ks], cont[:, :, :N_GRAHA, s0 + ks:s0 + 2 * ks] = np.sin(elong), np.cos(elong)

    out = {"cat": cat, "cont": cont, "edges": _edges(sign, house, deg_p, nak)}
    if with_derived:
        out.update(_derived(rec, sign, deg_p))
    return out


def _derived(rec: np.ndarray, sign: np.ndarray, deg_p: np.ndarray) -> dict[str, np.ndarray]:
    B, V, _ = sign.shape
    dcat = np.empty((B, V, N, len(DCAT_FIELDS)), np.int16)
    dcat[..., 0], dcat[..., 1], dcat[..., 2] = len(DIGNITIES), len(BALADI), len(JAGRADADI)
    g = np.arange(N_GRAHA)
    dcat[:, :, :N_GRAHA, 0] = _DIG[g, sign[:, :, :N_GRAHA], deg_p[:, :, :N_GRAHA].astype(np.int64)]
    dcat[:, 0, :N_GRAHA, 0] = rec["dignity"]                       # D1: the engine's record
    dcat[:, :, :N_GRAHA, 1] = rec["baladi"][:, None, :]
    dcat[:, :, :N_GRAHA, 2] = rec["jagradadi"][:, None, :]

    der = np.zeros((B, V, N, DERIVED_WIDTH), np.float32)
    der[:, :, :7, :7] = (rec["shadbala"] / 60.0)[:, None]          # rupas
    d1_sign = rec["vsign"][:, 0, :7].astype(np.int64)              # BAV: bindus in own D1 sign
    der[:, :, :7, 7] = (np.take_along_axis(rec["bav"], d1_sign[..., None], 2)[..., 0] / 8.0)[:, None]
    der[:, :, B0:, 8] = np.take_along_axis(rec["sav"][:, None, :].repeat(V, 1),
                                           sign[:, :, B0:] % 12, 2) / 56.0
    bits = (rec["moods"][..., None] >> np.arange(len(MOODS))) & 1  # [B, 9, 11]
    der[:, :, :N_GRAHA, 9:] = bits[:, None]
    return {"dcat": dcat, "derived": der}


def _edges(sign: np.ndarray, house: np.ndarray, deg_p: np.ndarray, nak: np.ndarray) -> np.ndarray:
    B, V, _ = sign.shape
    e = np.zeros((B, V, N, N, E), np.float16)
    gs = sign[:, :, :N_GRAHA]                                      # [B, V, 9]
    gh = house[:, :, :N_GRAHA]
    same_sign = gs[..., :, None] == gs[..., None, :]
    off = (gs[..., None, :] - gs[..., :, None]) % 12               # signs from i to j
    hoff = (np.arange(12) - gh[..., None]) % 12                    # houses from i to bhava h
    eye = np.eye(N_GRAHA, dtype=bool)
    for i, offsets in enumerate(_SPECIAL):
        e[:, :, i, :N_GRAHA, 0] = off[:, :, i] == 6
        e[:, :, i, B0:, 0] = hoff[:, :, i] == 6
        for o in offsets:
            e[:, :, i, :N_GRAHA, 1] += off[:, :, i] == o
            e[:, :, i, B0:, 1] += hoff[:, :, i] == o
    ddeg = np.abs(deg_p[:, :, :N_GRAHA, None] - deg_p[:, :, None, :N_GRAHA])
    e[:, :, :N_GRAHA, :N_GRAHA, 2] = np.where(same_sign & ~eye, 1.0 - ddeg / 30.0, 0.0)
    # Lordship: each graha to the bhavas whose sign it rules (Rahu and Ketu rule none).
    bh_sign = sign[:, :, B0:]                                    # [B, V, 12]
    e[:, :, :N_GRAHA, B0:, 3] = _LORD[bh_sign][:, :, None, :] == np.arange(N_GRAHA)[:, None]
    # Occupancy: grahas and Lagna-type nodes to the bhava they sit in.
    pts = slice(0, B0)
    e[:, :, pts, B0:, 4] = house[:, :, pts, None] == np.arange(12)
    # Nakshatra lord: grahas and Lagna-type nodes to the graha ruling their nakshatra.
    e[:, :, pts, :N_GRAHA, 5] = _NAK_LORD[nak][..., None] == np.arange(N_GRAHA)
    # Parivartana: i in a sign of j and j in a sign of i (the seven grahas).
    lord7 = _LORD[gs[:, :, :7]]
    j7 = np.arange(7)
    pv = (lord7[..., :, None] == j7) & (lord7[..., None, :] == j7[:, None]) & ~np.eye(7, dtype=bool)
    e[:, :, :7, :7, 6] = pv
    e[:, :, :N_GRAHA, :N_GRAHA, 7] = _RELATION
    e[..., E - 1] = 1.0
    return e
