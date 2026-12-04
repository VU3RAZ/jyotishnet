# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""The birth-window ensemble and its stability scores (design doc: Layer 1 "Birth-time
uncertainty"; M6).

A recorded birth time is uncertain by a window set from its Rodden rating (AA ±2 min,
A ±5, B ±15, C or unrated ±30). The chart is built at K = 16 times spread evenly over the
window (the midpoints of 16 equal slices, so the same chart always gives the same
ensemble), each conclusion is taken from all 16, and its **stability** is the share of
the 16 that give the modal answer ("D9 Lagna 9/16").

The M6 gate is that stability tracks the actual flip rate: if the birth really fell at an
unknown moment anywhere in the window, a conclusion with stability s should be right
(equal its modal value) with probability s. ``evaluate`` measures this on synthetic
charts: for each chart, besides the 16 ensemble charts, Layer 0 labels T further charts
at times drawn uniformly over the window ("true" times), and each conclusion's stability
is compared with the share of true times at which it holds. Stability levels are pooled
and reported as a calibration table and its expected calibration error (ECE).

Conclusions are scored from Layer 0 (the engine's ensemble) and, given a checkpoint,
from the network's predictions on the same 16 charts (its votes), against the same
Layer 0 truths.

Usage: ``python -m jyotishnet_model.ensemble generate --out data/synth/ensemble --n 20000``
then ``python -m jyotishnet_model.ensemble evaluate --data data/synth/ensemble
[--checkpoint runs/pretrain-7/checkpoint.pt] --out ensemble-eval.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from jyotishnet_engine import stability as _engine

from . import synth

RATING_WINDOW_MIN = _engine.RATING_WINDOW_MIN   # the app's windows (jyotishnet_engine.stability)
K = _engine.K
SEED = 50                       # charts for the ensemble tests (training uses 1, held-out 2)


def offsets(window_min: float, k: int = K) -> np.ndarray:
    """Minutes from the recorded time: the midpoints of k equal slices of ±window."""
    return np.array(_engine.offsets(window_min, k))


def true_offsets(seed: int, index: int, window_min: float, t: int) -> np.ndarray:
    digest = hashlib.blake2b(f"truth:{seed}:{index}:{window_min}".encode(), digest_size=8).digest()
    rng = np.random.default_rng(int.from_bytes(digest, "little"))
    return rng.uniform(-window_min, window_min, t)


def make_records(seed: int, index: int, window_min: float, k: int = K, t: int = K) -> np.ndarray:
    """[k + t] chart records: the ensemble, then the true-time draws."""
    shifts = np.concatenate([offsets(window_min, k), true_offsets(seed, index, window_min, t)])
    return np.stack([synth.make_record(seed, index, shift_min=float(s)) for s in shifts])


def _job(args: tuple[int, int, int, float, int, int, str]) -> str:
    seed, start, count, window, k, t, path = args
    if not Path(path).exists():
        recs = np.stack([make_records(seed, i, window, k, t) for i in range(start, start + count)])
        tmp = path + ".tmp.npy"
        np.save(tmp, recs)
        os.replace(tmp, path)
    return path


def generate(out: Path, n: int, seed: int = SEED, k: int = K, t: int = K,
             ratings: tuple[str, ...] = tuple(RATING_WINDOW_MIN), shard: int = 500,
             workers: int = 1) -> None:
    jobs = []
    for r in ratings:
        (out / r).mkdir(parents=True, exist_ok=True)
        jobs += [(seed, s, min(shard, n - s), RATING_WINDOW_MIN[r], k, t,
                  str(out / r / f"shard-{s // shard:05d}.npy")) for s in range(0, n, shard)]
    t0 = time.time()
    with Pool(workers) as pool:
        for i, _ in enumerate(pool.imap_unordered(_job, jobs), 1):
            if i % 20 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} shards, {time.time() - t0:.0f} s", flush=True)
    (out / "manifest.json").write_text(json.dumps({
        "seed": seed, "n": n, "k": k, "t": t, "windows_min": {r: RATING_WINDOW_MIN[r] for r in ratings},
        "rule_ids": list(synth.RULE_IDS), "vargas": list(synth.MODEL_VARGAS),
        "seconds": round(time.time() - t0)}, indent=1))


def load(folder: Path, rating: str) -> np.ndarray:
    files = sorted((folder / rating).glob("shard-*.npy"))
    return np.concatenate([np.load(f) for f in files])


# ---- stability and calibration ---------------------------------------------------------

def stability(votes: np.ndarray, truth: np.ndarray, n_values: int) -> tuple[np.ndarray, np.ndarray]:
    """votes [N, K, ...] and truth [N, T, ...] of integer conclusions in 0..n_values-1.
    Returns the modal count among the K votes [N, ...] and the share of true times that
    equal the modal value [N, ...]."""
    counts = np.stack([(votes == v).sum(1) for v in range(n_values)], -1)   # [N, ..., n]
    modal = counts.argmax(-1)
    agree = (truth == modal[:, None]).mean(1)
    return counts.max(-1), agree


def calibration(count: np.ndarray, agree: np.ndarray, k: int = K) -> dict:
    """Pool conclusions by stability level (modal count / k): the table and its ECE."""
    count, agree = count.ravel(), agree.ravel()
    rows, ece = [], 0.0
    for c in range(1, k + 1):
        m = count == c
        if not m.any():
            continue
        a = float(agree[m].mean())
        rows.append({"stability": f"{c}/{k}", "n": int(m.sum()), "right": round(a, 4)})
        ece += m.sum() * abs(c / k - a)
    unstable = float((count < k).mean())
    # The same over the conclusions that are not unanimous: most are 16/16 and right, and
    # would hide any miscalibration among the rest.
    u = count < k
    ece_u = (sum(r["n"] * abs(int(r["stability"].split("/")[0]) / k - r["right"])
                 for r in rows if r["stability"] != f"{k}/{k}") / u.sum()) if u.any() else 0.0
    return {"ece": round(ece / count.size, 4), "ece_unstable": round(ece_u, 4),
            "share_unstable": round(unstable, 4),
            "flip_rate": round(1 - float(agree.mean()), 4), "table": rows}


def conclusions(recs: np.ndarray) -> dict[str, tuple[np.ndarray, int]]:
    """Layer 0 conclusions of records [..., ] as (integer array, number of values)."""
    la = synth.POINTS.index("La")
    out = {f"lagna_D{v}": (recs["vsign"][..., j, la].astype(np.int64), 12)
           for j, v in enumerate(synth.MODEL_VARGAS)}
    out.update({f"grahas_D{v}": (recs["vsign"][..., j, :9].astype(np.int64), 12)
                for j, v in enumerate(synth.MODEL_VARGAS)})
    out["yogas"] = (recs["yoga_present"].astype(np.int64), 2)
    out["dignity"] = (recs["dignity"][..., :7].astype(np.int64), len(synth.DIGNITIES))  # as trained
    return out


def engine_report(recs: np.ndarray, k: int) -> dict:
    ens, tru = conclusions(recs[:, :k]), conclusions(recs[:, k:])
    return {name: calibration(*stability(v, tru[name][0], n), k) for name, (v, n) in ens.items()}


def model_votes(recs: np.ndarray, checkpoint: Path, batch: int = 2048) -> dict[str, np.ndarray]:
    """The network's conclusions on records [N, K]: yogas (logit > 0) and D1 dignity of
    the seven grahas (the nodes' dignity is not a training target)."""
    import torch

    from .model import EncoderConfig, PretrainModel
    from .temporal_model import StageTwoModel
    from .train import collate

    ck = torch.load(checkpoint, map_location="cpu")
    cfg = EncoderConfig(**ck["encoder"])
    model = (StageTwoModel if ck.get("stage", 1) == 2 else PretrainModel)(cfg)
    model.load_state_dict(ck["model"])
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev).eval()
    flat = recs.reshape(-1)
    yogas, dignity = [], []
    rng = np.random.default_rng(0)
    with torch.no_grad(), torch.autocast(dev, dtype=torch.bfloat16, enabled=dev == "cuda"):
        for s in range(0, len(flat), batch):
            b = collate(flat[s:s + batch], cfg.use_derived, 0.0, rng)
            b.pop("targets"), b.pop("mask_varga")
            pred = model({k: v.to(dev) for k, v in b.items()})
            yogas.append((pred["yoga_present"] > 0).cpu().numpy())
            dignity.append(pred["dignity"][:, :7].float().argmax(-1).cpu().numpy())
    shape = recs.shape
    return {"yogas": np.concatenate(yogas).reshape(*shape, -1).astype(np.int64),
            "dignity": np.concatenate(dignity).reshape(*shape, -1).astype(np.int64)}


def model_report(recs: np.ndarray, k: int, checkpoint: Path) -> dict:
    votes = model_votes(recs[:, :k], checkpoint)
    tru = conclusions(recs[:, k:])
    return {name: calibration(*stability(v, tru[name][0], tru[name][1]), k)
            for name, v in votes.items()}


def evaluate(folder: Path, checkpoint: Path | None = None) -> dict:
    meta = json.loads((folder / "manifest.json").read_text())
    k = meta["k"]
    out: dict = {"data": meta}
    for r in meta["windows_min"]:
        recs = load(folder, r)
        out[r] = {"engine": engine_report(recs, k)}
        if checkpoint:
            out[r]["model"] = model_report(recs, k, checkpoint)
        print(r, json.dumps({src: {n: v["ece"] for n, v in rep.items()}
                             for src, rep in out[r].items()}), flush=True)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--out", type=Path, required=True)
    g.add_argument("--n", type=int, required=True)
    g.add_argument("--seed", type=int, default=SEED)
    g.add_argument("--k", type=int, default=K)
    g.add_argument("--t", type=int, default=K, help="true-time draws per chart")
    g.add_argument("--shard", type=int, default=500)
    g.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    e = sub.add_parser("evaluate")
    e.add_argument("--data", type=Path, required=True)
    e.add_argument("--checkpoint", type=Path)
    e.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        generate(a.out, a.n, a.seed, a.k, a.t, shard=a.shard, workers=a.workers)
    else:
        a.out.write_text(json.dumps(evaluate(a.data, a.checkpoint), indent=1))


if __name__ == "__main__":
    main()
