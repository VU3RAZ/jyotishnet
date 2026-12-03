# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Synthetic charts for pretraining (design doc: Training curriculum, stage 1).

Random birth moments and places, each built and labelled by the Layer 0 engine, written
as compact records in sharded ``.npz`` files. A record holds what the engine computed,
not network tensors: the graph features (``jyotishnet_model.graph``) are built from it
when the data is loaded, so 10 million charts take about 15 GB instead of hundreds.

Sampling (one chart per index, reproducible from ``(seed, index)`` alone):

- moment: uniform in Universal Time from 1900-01-01 to 2030-12-31 (the design's range);
- latitude: uniform in degrees within +/-66, the engine's limit (polar births have no
  sunrise, see docs/DECISIONS.md "Polar births"); longitude uniform;
- school config: the default ``SchoolConfig`` (JHora conventions, whole-sign houses,
  decision #1). Other configs get their own ``config_id`` when added.

Train and held-out sets come from different seeds, so no chart appears in both.

Labels (the pretraining targets): yoga present/cancelled for every rule, Shadbala
components and total, Ashtakavarga (BAV and SAV), D1 dignity, avasthas, and the sign of
every point in every model varga.

Usage: ``python -m jyotishnet_model.synth --n 1000000 --seed 1 --out data/synth/train``
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from jyotishnet_engine import __version__ as ENGINE_VERSION
from jyotishnet_engine.ashtakavarga import ashtakavarga
from jyotishnet_engine.avasthas import BALADI, JAGRADADI, MOODS, avasthas
from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.config import DEFAULT_CONFIG, SchoolConfig
from jyotishnet_engine.constants import GRAHAS, MODEL_VARGAS
from jyotishnet_engine.shadbala import shadbala
from jyotishnet_engine.timeutil import BirthData
from jyotishnet_engine.vargas import varga_longitude
from jyotishnet_engine.yogas import COMBUST_ORB, COMBUST_ORB_RETRO, find_yogas, load_rules

FORMAT_VERSION = 1

# Points carried per varga: the nine grahas, then the four Lagna-type nodes of the
# graph schema (Lagna, Hora Lagna, Ghati Lagna, Pranapada).
LAGNA_POINTS = ("La", "HL", "GL", "PP")
POINTS = tuple(GRAHAS) + LAGNA_POINTS
SEVEN = tuple(GRAHAS[:7])                       # Shadbala and BAV grahas, Sun to Saturn
DIGNITIES = ("exalted", "moolatrikona", "own", "friend", "neutral", "enemy",
             "debilitated", "node")
SHADBALA_PARTS = ("sthana", "dig", "kala", "cheshta", "naisargika", "drik", "total")

START = datetime(1900, 1, 1, tzinfo=timezone.utc)
END = datetime(2031, 1, 1, tzinfo=timezone.utc)
MAX_ABS_LATITUDE = 66.0

RULE_IDS = tuple(r.id for r in load_rules())
CONFIGS = {0: DEFAULT_CONFIG}

P, V, R = len(POINTS), len(MODEL_VARGAS), len(RULE_IDS)
DTYPE = np.dtype([
    ("index", "<i8"),             # sample index within its seed
    ("config_id", "u1"),          # key of CONFIGS
    ("jd_ut", "<f8"),
    ("latitude", "<f4"),
    ("longitude", "<f4"),
    ("lon", "<f8", (P,)),         # sidereal D1 longitude of each point, degrees
    ("speed", "<f4", (9,)),       # graha speed, degrees per day
    ("retrograde", "?", (9,)),
    ("combust", "?", (9,)),
    ("dignity", "u1", (9,)),      # index into DIGNITIES (D1)
    ("vsign", "u1", (V, P)),      # sign 0..11 of each point in each model varga
    ("vdeg", "<f4", (V, P)),      # degree within that sign, 0..30
    ("shadbala", "<f4", (7, 7)),  # SEVEN x SHADBALA_PARTS, virupas
    ("bav", "u1", (7, 12)),       # bindus by sign, SEVEN x Aries..Pisces
    ("sav", "<u2", (12,)),
    ("baladi", "u1", (9,)),       # index into BALADI
    ("jagradadi", "u1", (9,)),    # index into JAGRADADI
    ("moods", "<u2", (9,)),       # bit i set = MOODS[i]
    ("yoga_present", "?", (R,)),  # by RULE_IDS
    ("yoga_cancelled", "?", (R,)),
])


def sample_birth(seed: int, index: int) -> BirthData:
    """The birth moment and place of chart ``index`` under ``seed`` (UT, offset 0)."""
    digest = hashlib.blake2b(f"{seed}:{index}".encode(), digest_size=8).digest()
    rng = random.Random(int.from_bytes(digest, "little"))
    seconds = rng.uniform(0.0, (END - START).total_seconds())
    moment = (START + timedelta(seconds=seconds)).replace(tzinfo=None)
    return BirthData(local_datetime=moment,
                     latitude=rng.uniform(-MAX_ABS_LATITUDE, MAX_ABS_LATITUDE),
                     longitude=rng.uniform(-180.0, 180.0), utc_offset_hours=0.0)


def _combust(code: str, lon: float, sun: float, retro: bool) -> bool:
    if code not in COMBUST_ORB:
        return False
    orb = (COMBUST_ORB_RETRO if retro else COMBUST_ORB).get(code, COMBUST_ORB[code])
    return abs((lon - sun + 180.0) % 360.0 - 180.0) < orb


def make_record(seed: int, index: int, config_id: int = 0, shift_min: float = 0.0) -> np.ndarray:
    """One labelled chart as a record of DTYPE (shape ()); ``shift_min`` moves the birth
    moment by that many minutes (the birth-window ensemble, ``jyotishnet_model.ensemble``)."""
    cfg: SchoolConfig = CONFIGS[config_id]
    birth = sample_birth(seed, index)
    if shift_min:
        birth = dataclasses.replace(birth, local_datetime=birth.local_datetime
                                    + timedelta(minutes=shift_min))
    chart = build_chart(birth, cfg, vargas=MODEL_VARGAS)
    rec = np.zeros((), DTYPE)
    rec["index"], rec["config_id"], rec["jd_ut"] = index, config_id, chart.jd_ut
    rec["latitude"], rec["longitude"] = birth.latitude, birth.longitude

    pts = {**chart.grahas, "La": chart.lagna, **{k: chart.special[k] for k in LAGNA_POINTS[1:]}}
    sun = chart.grahas["Su"].longitude
    for i, code in enumerate(POINTS):
        p = pts[code]
        rec["lon"][i] = p.longitude
        for j, n in enumerate(MODEL_VARGAS):
            sign = p.vargas[n]
            deg = varga_longitude(p.longitude, n, cfg.hora_scheme, cfg.rudramsa_scheme,
                                  cfg.d108_scheme) - sign * 30.0
            rec["vsign"][j, i] = sign
            rec["vdeg"][j, i] = min(max(deg, 0.0), np.nextafter(np.float32(30), 0))
        if i < 9:
            rec["speed"][i] = p.speed
            rec["retrograde"][i] = bool(p.retrograde)
            rec["combust"][i] = _combust(code, p.longitude, sun, bool(p.retrograde))
            rec["dignity"][i] = DIGNITIES.index(p.dignity)

    strengths = shadbala(chart, birth, cfg)
    for i, code in enumerate(SEVEN):
        s = strengths[code]
        rec["shadbala"][i] = (sum(s.sthana.values()), s.dig, sum(s.kala.values()),
                              s.cheshta, s.naisargika, s.drik, s.total)
    av = ashtakavarga(chart)
    for i, code in enumerate(SEVEN):
        rec["bav"][i] = av.bav[code]
    rec["sav"] = av.sav
    for i, (code, a) in enumerate(avasthas(chart).items()):
        assert code == GRAHAS[i]
        rec["baladi"][i] = BALADI.index(a.baladi)
        rec["jagradadi"][i] = JAGRADADI.index(a.jagradadi)
        rec["moods"][i] = sum(1 << MOODS.index(m) for m in a.moods)
    for y in find_yogas(chart, include_absent=True, birth=birth, cfg=cfg):
        k = RULE_IDS.index(y.id)
        rec["yoga_present"][k] = y.present
        rec["yoga_cancelled"][k] = y.cancelled
    return rec


def make_records(seed: int, start: int, count: int, config_id: int = 0) -> np.ndarray:
    out = np.zeros(count, DTYPE)
    for k in range(count):
        out[k] = make_record(seed, start + k, config_id)
    return out


def _shard_job(args: tuple[int, int, int, int, str, tuple[str, ...]]) -> str:
    seed, start, count, config_id, path, keep = args
    target = Path(path)
    if not target.exists():
        tmp = target.with_name(target.stem + ".part.npz")
        recs = make_records(seed, start, count, config_id)
        if keep:
            recs = recs[recs["yoga_present"][:, [RULE_IDS.index(r) for r in keep]].any(1)]
        np.savez_compressed(tmp, records=recs)
        os.replace(tmp, target)
    return path


def manifest(seed: int, n: int, shard_size: int, config_id: int,
             keep: tuple[str, ...] = ()) -> dict:
    extra = {"keep_only_with": list(keep)} if keep else {}
    return {**extra,
        "format_version": FORMAT_VERSION, "engine_version": ENGINE_VERSION,
        "seed": seed, "n": n, "shard_size": shard_size, "config_id": config_id,
        "config_key": CONFIGS[config_id].key(), "points": list(POINTS),
        "vargas": list(MODEL_VARGAS), "rule_ids": list(RULE_IDS),
        "dignities": list(DIGNITIES), "shadbala_parts": list(SHADBALA_PARTS),
        "baladi": list(BALADI), "jagradadi": list(JAGRADADI), "moods": list(MOODS),
        "sampling": {"start": START.isoformat(), "end": END.isoformat(),
                     "max_abs_latitude": MAX_ABS_LATITUDE},
    }


def generate(out: Path, n: int, seed: int, shard_size: int = 50_000, workers: int = 1,
             config_id: int = 0, keep: tuple[str, ...] = ()) -> list[Path]:
    """Write ``n`` charts in shards under ``out``. Finished shards are kept on a rerun,
    so an interrupted run resumes; a manifest that differs refuses the folder.

    With ``keep`` (yoga rule ids), only charts with at least one of those yogas are
    written: a test set for rare yogas, mined from ``n`` sampled charts."""
    out.mkdir(parents=True, exist_ok=True)
    meta = manifest(seed, n, shard_size, config_id, tuple(keep))
    mpath = out / "manifest.json"
    if mpath.exists():
        old = json.loads(mpath.read_text())
        if old != meta:
            raise SystemExit(f"{mpath} was written with other settings; use a new folder")
    else:
        mpath.write_text(json.dumps(meta, indent=1))
    jobs = [(seed, s, min(shard_size, n - s), config_id, str(out / f"shard-{s // shard_size:05d}.npz"),
             tuple(keep))
            for s in range(0, n, shard_size)]
    if workers <= 1:
        return [Path(_shard_job(j)) for j in jobs]
    with Pool(workers) as pool:
        return [Path(p) for p in pool.imap(_shard_job, jobs)]


def load(folder: Path) -> tuple[dict, np.ndarray]:
    """The manifest and all records of a generated folder, in index order."""
    meta = json.loads((folder / "manifest.json").read_text())
    shards = sorted(folder.glob("shard-[0-9]*.npz"))
    return meta, np.concatenate([np.load(s)["records"] for s in shards]) if shards else np.zeros(0, DTYPE)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True,
                    help="different seeds for train and held-out sets")
    ap.add_argument("--shard-size", type=int, default=50_000)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--keep", nargs="*", default=[], metavar="RULE",
                    help="keep only charts with one of these yogas (a rare-yoga test set)")
    a = ap.parse_args(argv)
    unknown = set(a.keep) - set(RULE_IDS)
    if unknown:
        raise SystemExit(f"unknown yoga rules: {sorted(unknown)}")
    t0 = time.perf_counter()
    paths = generate(a.out, a.n, a.seed, a.shard_size, a.workers, keep=tuple(a.keep))
    dt = time.perf_counter() - t0
    size = sum(p.stat().st_size for p in paths)
    print(f"{a.n} charts in {len(paths)} shards, {size / 1e6:.1f} MB, {dt:.0f} s")


if __name__ == "__main__":
    main()
