# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Dates in a life, for the temporal encoder (design doc: Layer 2 "Temporal encoder";
Training curriculum, stage 2).

For each synthetic chart (``jyotishnet_model.synth``) Q query dates are drawn, and Layer 0
labels each one: the Vimshottari dasha chain running then (maha, antar, pratyantar), and
the gochara of the nine transiting grahas against the natal chart (good house from the
natal Moon, vedha, tara, kakshya bindu) with Saturn's phase from the Moon (Sade Sati,
Kantaka, Ashtama). Records are joined to the chart records by ``index``.

Network inputs built here (``featurize``):

- dasha tokens: the 10 mahadashas from the one running at birth, each followed by its 9
  antardashas (100 tokens), with lord, level and start and end in dasha years from birth.
  Vimshottari periods in years depend only on the natal Moon's longitude, so they are
  computed here (vectorised) rather than stored; ``tests/test_temporal.py`` checks them
  against the engine's ``dasha.vimshottari``. Pratyantardashas are not tokens: the
  network has to place the query inside the antardasha itself.
- transit tokens: each transiting graha's house from the natal Lagna and Moon, its
  nakshatra, its longitude relative to the natal Lagna and Moon as Fourier features,
  retrograde, speed, and its Ashtakavarga transit scores (own natal BAV bindus and SAV in
  the transit sign), as the design specifies. Also each graha's kakshya (which eighth
  of the sign, 3°45' each, it is in) and, for the seven, the natal prastara row for the
  transit sign: which of the eight contributors gave a bindu there, in kakshya-lord order
  (Saturn, Jupiter, Mars, Sun, Venus, Mercury, Moon, Lagna). Without it the kakshya label
  needs a lookup the transit token cannot make (pretrain-6: 90.4%).
- the query: its age in dasha years.

A dasha year is the configured year (solar by default, as JHora); query ages are drawn
uniformly in dasha years over 0-100 and converted to a moment with ``dasha.YearClock``.

Usage: ``python -m jyotishnet_model.temporal --charts data/synth/train --q 2 \\
    --out data/synth/train-temporal``
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import random
import time
from datetime import timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from jyotishnet_engine import __version__ as ENGINE_VERSION
from jyotishnet_engine.ashtakavarga import ashtakavarga, bav_table
from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.constants import GRAHAS, NAKSHATRA_SPAN, VIMSHOTTARI_LORDS, VIMSHOTTARI_YEARS
from jyotishnet_engine.dasha import YearClock, running, vimshottari
from jyotishnet_engine.transits import KAKSHYA_LORDS, gochara, sade_sati_phase

from . import synth
from .graph import FOURIER_K, MEAN_SPEED

FORMAT_VERSION = 1
MAX_AGE_YEARS = 100.0
N_MAHA, N_ANTAR = 10, 9
T_DASHA = N_MAHA * (1 + N_ANTAR)                       # 100 dasha tokens
SATURN_PHASES = (None, "rising", "peak", "setting", "kantaka", "ashtama")
TRANSIT_CONT = 4 * len(FOURIER_K) + 5                  # see ``featurize``
N_KAKSHYA = len(KAKSHYA_LORDS)
# _PRASTARA[target, contributor, house - 1]: contributor gives target a bindu in the sign
# that many houses from it; contributors in kakshya-lord order. The default ("pvr")
# table, as the chart records' BAV.
_PRASTARA = np.zeros((7, N_KAKSHYA, 12), bool)
for _t, _row in enumerate(bav_table().values()):
    for _c, _code in enumerate(KAKSHYA_LORDS):
        _PRASTARA[_t, _c, np.array(_row[_code]) - 1] = True

DTYPE = np.dtype([
    ("index", "<i8"),              # chart index within its seed (joins synth records)
    ("q", "u1"),                   # query number for that chart
    ("years", "<f8"),              # query age in dasha years
    ("jd_ut", "<f8"),              # query moment
    ("t_lon", "<f8", (9,)),        # transit sidereal longitudes, GRAHAS order
    ("t_speed", "<f4", (9,)),      # degrees per day
    ("run", "u1", (3,)),           # running maha, antar, pratyantar lord (GRAHAS index)
    ("good", "?", (9,)),           # in a good house from the natal Moon
    ("obstructed", "?", (9,)),     # that good house is obstructed (vedha)
    ("tara", "u1", (9,)),          # tara 1..9 minus 1
    ("kakshya_good", "?", (7,)),   # the kakshya lord gave a bindu (Sun..Saturn)
    ("saturn_phase", "u1"),        # index into SATURN_PHASES
])

# Vimshottari in GRAHAS indices.
_SEQ = np.array([GRAHAS.index(x) for x in VIMSHOTTARI_LORDS])          # order of lords
_YEARS = np.array([VIMSHOTTARI_YEARS[x] for x in VIMSHOTTARI_LORDS], np.float64)


def sample_years(seed: int, index: int, q: int) -> float:
    digest = hashlib.blake2b(f"t{seed}:{index}:{q}".encode(), digest_size=8).digest()
    return random.Random(int.from_bytes(digest, "little")).uniform(0.0, MAX_AGE_YEARS)


def make_records(seed: int, index: int, n_q: int, config_id: int = 0) -> np.ndarray:
    """The ``n_q`` labelled query dates of chart ``index`` (of ``synth`` seed ``seed``)."""
    cfg = synth.CONFIGS[config_id]
    birth = synth.sample_birth(seed, index)
    natal = build_chart(birth, cfg, [1])
    av = ashtakavarga(natal)
    # Lords and spans in dasha years do not depend on the year length; a fixed year turns
    # "years after birth" into a Julian day without ephemeris calls.
    fixed = dataclasses.replace(cfg, dasha_year_mode="fixed")
    periods = vimshottari(natal.grahas["Mo"].longitude, natal.jd_ut, fixed, levels=3)
    clock = YearClock(natal.jd_ut, cfg)
    moon_sign = natal.grahas["Mo"].sign
    out = np.zeros(n_q, DTYPE)
    for q in range(n_q):
        r = out[q]
        y = sample_years(seed, index, q)
        jd = clock.jd(y)
        r["index"], r["q"], r["years"], r["jd_ut"] = index, q, y, jd
        chain = running(periods, natal.jd_ut + y * fixed.dasha_year_days)
        r["run"] = [GRAHAS.index(p.lord) for p in chain]
        when = dataclasses.replace(birth, local_datetime=birth.local_datetime
                                   + timedelta(days=jd - natal.jd_ut))
        tr = build_chart(when, cfg, [1])
        g = gochara(natal, tr, cfg, av, with_murthi=False)
        for i, code in enumerate(GRAHAS):
            tp = g[code]
            r["t_lon"][i] = tr.grahas[code].longitude
            r["t_speed"][i] = tr.grahas[code].speed
            r["good"][i], r["obstructed"][i] = tp.good, bool(tp.vedha_from)
            r["tara"][i] = tp.tara_number - 1
            if i < 7:
                r["kakshya_good"][i] = bool(tp.kakshya_good)
        r["saturn_phase"] = SATURN_PHASES.index(sade_sati_phase(tr.grahas["Sa"].sign, moon_sign))
    return out


def dasha_tokens(moon_lon: np.ndarray) -> dict[str, np.ndarray]:
    """Vimshottari mahadashas and antardashas from the natal Moon's longitude [B]:
    ``lord`` [B, 100] (GRAHAS index), ``level`` (0 maha, 1 antar), ``start`` and ``end``
    in dasha years from birth. Token order: maha 1, its 9 antars, maha 2, ..."""
    lon = np.asarray(moon_lon, np.float64) % 360.0
    nak = np.minimum((lon // NAKSHATRA_SPAN).astype(np.int64), 26)
    frac = (lon - nak * NAKSHATRA_SPAN) / NAKSHATRA_SPAN
    first = nak % 9                                                   # position in _SEQ
    B = len(lon)
    md = (first[:, None] + np.arange(N_MAHA)) % 9                     # [B, 10] seq positions
    md_len = _YEARS[md]
    md_start = np.cumsum(md_len, 1) - md_len - (frac * _YEARS[first])[:, None]
    ad = (md[..., None] + np.arange(N_ANTAR)) % 9                     # [B, 10, 9]
    ad_len = md_len[..., None] * _YEARS[ad] / _YEARS.sum()
    ad_start = md_start[..., None] + np.cumsum(ad_len, 2) - ad_len
    lord = np.concatenate([_SEQ[md][..., None], _SEQ[ad]], 2).reshape(B, T_DASHA)
    level = np.tile(np.r_[0, np.ones(N_ANTAR, np.int64)], N_MAHA)[None].repeat(B, 0)
    start = np.concatenate([md_start[..., None], ad_start], 2).reshape(B, T_DASHA)
    end = np.concatenate([(md_start + md_len)[..., None], ad_start + ad_len], 2).reshape(B, T_DASHA)
    return {"lord": lord, "level": level, "start": start, "end": end}


def featurize(charts: np.ndarray, dates: np.ndarray) -> dict[str, np.ndarray]:
    """Network inputs for chart records [B] (``synth.DTYPE``) and one query date each [B]."""
    assert (charts["index"] == dates["index"]).all(), "chart and date records out of step"
    B = len(charts)
    tok = dasha_tokens(charts["lon"][:, 1])
    la, mo = charts["lon"][:, synth.POINTS.index("La")], charts["lon"][:, 1]
    t_lon = dates["t_lon"]
    t_sign = (t_lon // 30).astype(np.int64) % 12
    cat = np.empty((B, 9, 4), np.int16)
    cat[..., 0] = np.arange(9)
    cat[..., 1] = (t_sign - (la // 30).astype(np.int64)[:, None]) % 12     # house from Lagna - 1
    cat[..., 2] = (t_sign - (mo // 30).astype(np.int64)[:, None]) % 12     # house from Moon - 1
    cat[..., 3] = np.minimum((t_lon // NAKSHATRA_SPAN).astype(np.int64), 26)
    k = len(FOURIER_K)
    cont = np.zeros((B, 9, TRANSIT_CONT), np.float32)
    for j, ref in enumerate((la, mo)):
        rad = np.deg2rad(t_lon - ref[:, None])[..., None] * np.array(FOURIER_K)
        cont[..., 2 * j * k:(2 * j + 1) * k] = np.sin(rad)
        cont[..., (2 * j + 1) * k:(2 * j + 2) * k] = np.cos(rad)
    s = 4 * k
    cont[..., s] = dates["t_speed"] < 0
    cont[:, 7:, s] = 1.0                                               # nodes: always retrograde
    cont[..., s + 1] = np.abs(dates["t_speed"]) / MEAN_SPEED
    bav = np.take_along_axis(charts["bav"].astype(np.float32), t_sign[:, :7, None], 2)[..., 0]
    cont[:, :7, s + 2] = bav / 8.0                                      # own BAV bindus there
    cont[:, :7, s + 4] = 1.0                                            # has a BAV
    cont[..., s + 3] = np.take_along_axis(charts["sav"].astype(np.float32), t_sign, 1) / 56.0
    kak = np.minimum(((t_lon % 30.0) / 3.75).astype(np.int64), N_KAKSHYA - 1)
    sign_of = (charts["lon"][:, [synth.POINTS.index(c) for c in KAKSHYA_LORDS]] // 30
               ).astype(np.int64)                                       # [B, 8]
    house = (t_sign[:, :7, None] - sign_of[:, None]) % 12               # [B, 7, 8]
    bindu = np.zeros((B, 9, N_KAKSHYA), np.float32)
    bindu[:, :7] = _PRASTARA[np.arange(7)[None, :, None], np.arange(N_KAKSHYA)[None, None], house]
    return {"t_kakshya": kak, "t_bindu": bindu,
            "d_lord": tok["lord"].astype(np.int64), "d_level": tok["level"].astype(np.int64),
            "d_start": tok["start"].astype(np.float32), "d_end": tok["end"].astype(np.float32),
            "t_cat": cat, "t_cont": cont, "q_years": dates["years"].astype(np.float32)}


def targets(dates: np.ndarray) -> dict[str, np.ndarray]:
    return {"run": dates["run"].astype(np.int64), "good": dates["good"].astype(np.float32),
            "obstructed": dates["obstructed"].astype(np.float32),
            "tara": dates["tara"].astype(np.int64),
            "kakshya_good": dates["kakshya_good"].astype(np.float32),
            "saturn_phase": dates["saturn_phase"].astype(np.int64)}


# ---- generation, in the same shard layout as the chart records ------------------------

def _shard_job(args: tuple[int, list[int], int, int, str]) -> str:
    seed, indices, n_q, config_id, path = args
    target = Path(path)
    if not target.exists():
        tmp = target.with_name(target.stem + ".part.npz")
        recs = (np.concatenate([make_records(seed, i, n_q, config_id) for i in indices])
                if indices else np.zeros(0, DTYPE))
        np.savez_compressed(tmp, records=recs)
        os.replace(tmp, target)
    return path


def generate(charts: Path, out: Path, n_q: int, workers: int = 1) -> list[Path]:
    """Label ``n_q`` dates for every chart in the ``synth`` folder ``charts``, one output
    shard per chart shard (so an interrupted run resumes)."""
    meta = json.loads((charts / "manifest.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    tmeta = {"format_version": FORMAT_VERSION, "engine_version": ENGINE_VERSION,
             "charts": str(charts), "seed": meta["seed"], "config_id": meta["config_id"],
             "q": n_q, "max_age_years": MAX_AGE_YEARS, "saturn_phases": [str(p) for p in SATURN_PHASES]}
    mpath = out / "manifest.json"
    if mpath.exists() and json.loads(mpath.read_text()) != tmeta:
        raise SystemExit(f"{mpath} was written with other settings; use a new folder")
    mpath.write_text(json.dumps(tmeta, indent=1))
    jobs = []
    for shard in sorted(charts.glob("shard-[0-9]*.npz")):
        idx = np.load(shard)["records"]["index"].tolist()
        jobs.append((meta["seed"], idx, n_q, meta["config_id"], str(out / shard.name)))
    if workers <= 1:
        return [Path(_shard_job(j)) for j in jobs]
    with Pool(workers) as pool:
        return [Path(p) for p in pool.imap_unordered(_shard_job, jobs)]


def load(folder: Path, n_charts: int | None = None) -> tuple[dict, np.ndarray]:
    """The manifest and the date records as an array [charts, q], in chart order."""
    meta = json.loads((folder / "manifest.json").read_text())
    recs = np.concatenate([np.load(s)["records"] for s in sorted(folder.glob("shard-[0-9]*.npz"))])
    recs = recs.reshape(-1, meta["q"])
    if n_charts is not None:
        recs = recs[:n_charts]
    return meta, recs


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--charts", type=Path, required=True, help="a synth folder")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--q", type=int, default=2, help="query dates per chart")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    paths = generate(a.charts, a.out, a.q, a.workers)
    print(f"{len(paths)} shards, {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
