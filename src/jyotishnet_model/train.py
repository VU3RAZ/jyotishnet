# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Pretraining (design doc: Training curriculum, stages 1-2; Build roadmap, phase 2).

Trains ``model.PretrainModel`` on synthetic records and checks agreement with the
engine on a held-out set made from another seed. Phase 2's gate: at least 99.5%
agreement with the engine on yogas and varga placements of held-out charts.

Defaults follow the design: AdamW, learning rate 3e-4 with cosine decay after a 2%
warm-up, batch 512 charts, bf16 mixed precision on CUDA.

Usage (on the GPU machine):
    python -m jyotishnet_model.train --train data/synth/train --heldout data/synth/heldout \\
        --out runs/pretrain-1 --epochs 3
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, IterableDataset, get_worker_info

from . import graph, synth, temporal
from .model import (EncoderConfig, PretrainModel, agreement, mask_vargas, targets, task_losses,
                    total_loss)
from .temporal_model import StageTwoModel, temporal_agreement, temporal_losses

DASHA_MASK_P = 0.15

GATE = 0.995
GATE_TASKS = ("yoga", "vsign")


class Batches(IterableDataset):
    """Featurised batches of records. Each epoch reshuffles; workers split the batches."""

    def __init__(self, records: np.ndarray, batch: int, shuffle: bool, seed: int,
                 with_derived: bool, mask_p: float, extra: np.ndarray | None = None,
                 dates: np.ndarray | None = None):
        # ``dates`` [charts, q]: dated queries (``temporal``); each batch takes one per chart.
        self.records, self.batch, self.shuffle, self.dates = records, batch, shuffle, dates
        self.seed, self.with_derived, self.mask_p = seed, with_derived, mask_p
        # Every chart once per epoch, plus the ``extra`` indices (repeats of charts with
        # rare yogas, see ``oversample``).
        self.items = np.arange(len(records))
        if extra is not None and len(extra):
            self.items = np.concatenate([self.items, extra])
        self.epoch = 0

    def __len__(self) -> int:
        return math.ceil(len(self.items) / self.batch)

    def __iter__(self):
        info = get_worker_info()
        wid, nw = (info.id, info.num_workers) if info else (0, 1)
        rng = np.random.default_rng((self.seed, self.epoch))
        order = rng.permutation(self.items) if self.shuffle else self.items
        for b in range(wid, len(self), nw):
            idx = np.sort(order[b * self.batch:(b + 1) * self.batch])
            yield collate(self.records[idx], self.with_derived, self.mask_p,
                          np.random.default_rng((self.seed, self.epoch, b)),
                          None if self.dates is None else self.dates[idx])


def oversample(records: np.ndarray, target: int, cap: int) -> tuple[np.ndarray, dict]:
    """Extra indices so that every yoga is seen in about ``target`` charts an epoch.

    A chart is repeated ``min(cap, target / n)`` times in all, where ``n`` is the number
    of training charts with its rarest yoga (no repeats when that is 1 or less). ``cap``
    limits how often one chart recurs, so the rarest yogas (Shakata: about 40 charts in
    10M) are not learnt by heart. Returns the indices and a per-yoga report.
    """
    present = records["yoga_present"].astype(bool)
    n = present.sum(0)
    factor = np.where(n > 0, np.minimum(cap, target / np.maximum(n, 1)), 1.0)
    want = np.where(present, factor, 1.0).max(1)
    reps = np.rint(want).astype(np.int64) - 1
    extra = np.repeat(np.arange(len(records)), np.maximum(reps, 0))
    seen = n + present[extra].sum(0)
    report = {rid: {"charts": int(n[i]), "seen_per_epoch": int(seen[i])}
              for i, rid in enumerate(synth.RULE_IDS) if seen[i] > n[i]}
    return extra, report


def moon_line(records: np.ndarray, within: float, reps: int) -> tuple[np.ndarray, dict]:
    """Extra indices: ``reps`` more copies of each chart whose Moon is close to benefic.

    Picks charts with the Moon in the 2nd or 12th from the D1 Lagna and the Sun-Moon arc
    within ``within`` degrees of 90 (the engine's benefic line). There the Moon's nature
    decides both Kartari yogas on the Lagna, the network's largest remaining error
    (``docs/runs/pretrain-4/``). Returns the indices and a short report.
    """
    lon = records["lon"]
    su, mo, la = synth.POINTS.index("Su"), synth.POINTS.index("Mo"), synth.POINTS.index("La")
    arc = np.abs((lon[:, mo] - lon[:, su] + 180.0) % 360.0 - 180.0)
    house = ((lon[:, mo] // 30).astype(int) - (lon[:, la] // 30).astype(int)) % 12 + 1
    pick = np.flatnonzero(((house == 2) | (house == 12)) & (np.abs(arc - 90.0) < within))
    extra = np.repeat(pick, reps)
    return extra, {"within_deg": within, "reps": reps, "charts": int(len(pick)),
                   "extra": int(len(extra))}


def collate(recs: np.ndarray, with_derived: bool, mask_p: float, rng,
            dates: np.ndarray | None = None) -> dict:
    f = graph.featurize(recs, with_derived=with_derived)
    batch = {k: torch.from_numpy(v) for k, v in f.items()}
    batch["config_id"] = torch.from_numpy(recs["config_id"].astype(np.int64))
    mask = rng.random((len(recs), recs["vsign"].shape[1])) < mask_p
    mask[:, 0] = False                                             # D1 is never hidden
    batch["mask_varga"] = torch.from_numpy(mask)
    batch["targets"] = targets(recs)
    if dates is not None:
        one = dates[np.arange(len(dates)), rng.integers(dates.shape[1], size=len(dates))]
        tf = temporal.featurize(recs, one)
        dmask = rng.random(tf["d_lord"].shape) < DASHA_MASK_P
        batch.update({k: torch.from_numpy(v) for k, v in tf.items()})
        batch["d_mask"] = torch.from_numpy(dmask)
        tt = {k: torch.from_numpy(v) for k, v in temporal.targets(one).items()}
        tt["d_lord"], tt["d_mask"] = batch["d_lord"], batch["d_mask"]
        batch["targets"].update(tt)
    return batch


def to_device(batch: dict, device) -> tuple[dict, dict]:
    tgt = {k: v.to(device, non_blocking=True) for k, v in batch.pop("targets").items()}
    b = {k: v.to(device, non_blocking=True) for k, v in batch.items()}
    tgt["mask_varga"] = b["mask_varga"]
    return mask_vargas(b, b.pop("mask_varga")), tgt


def lr_at(step: int, total: int, base: float, warmup: float = 0.02) -> float:
    w = max(1, int(total * warmup))
    if step < w:
        return base * (step + 1) / w
    return base * 0.5 * (1 + math.cos(math.pi * min(1.0, (step - w) / max(1, total - w))))


@torch.no_grad()
def evaluate(model: PretrainModel, loader, device, amp, limit: int | None = None) -> dict:
    model.eval()
    sums: dict[str, list[float]] = {}
    per_yoga = None
    n = 0
    for batch in loader:
        b, tgt = to_device(batch, device)
        with amp:
            pred = model(b)
        counts = agreement(pred, tgt)
        if "run" in pred:
            counts.update({f"t_{k}": v for k, v in temporal_agreement(pred, tgt).items()})
        for k, (c, t) in counts.items():
            s = sums.setdefault(k, [0.0, 0.0])
            s[0] += float(c)
            s[1] += float(t)
        ok = ((pred["yoga_present"] > 0).float() == tgt["yoga_present"])
        pos = tgt["yoga_present"]
        hits = torch.stack([(ok * pos).sum(0), pos.sum(0), ok.sum(0)]).double().cpu()
        per_yoga = hits if per_yoga is None else per_yoga + hits
        n += len(pos)
        if limit and n >= limit:
            break
    model.train()
    out = {k: c / max(t, 1) for k, (c, t) in sums.items()}
    out["charts"] = n
    out["per_yoga"] = {rid: {"recall": (float(per_yoga[0, i] / per_yoga[1, i]) if per_yoga[1, i] else None),
                             "present": int(per_yoga[1, i]), "accuracy": float(per_yoga[2, i] / n)}
                       for i, rid in enumerate(synth.RULE_IDS)}
    out["gate_passed"] = all(out[k] >= GATE for k in GATE_TASKS)
    return out


def load_matching(model: torch.nn.Module, path: Path) -> dict:
    """Load the weights of checkpoint ``path`` whose name and shape match ``model``'s (a
    stage-2 model starts from a stage-1 checkpoint; new parts keep their initialisation)."""
    src = torch.load(path, map_location="cpu")["model"]
    own = model.state_dict()
    ok = {k: v for k, v in src.items() if k in own and own[k].shape == v.shape}
    if "log_var" in src and "log_var" not in ok:     # stage-1 task weights, then the new tasks
        lv = own["log_var"].clone()
        lv[: len(src["log_var"])] = src["log_var"]
        ok["log_var"] = lv
    model.load_state_dict(ok, strict=False)
    return {"checkpoint": str(path), "loaded": len(ok), "of": len(own),
            "skipped": sorted(k for k in src if k not in ok)}


def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser(description="JyotishNet pretraining")
    ap.add_argument("--train", type=Path, required=True)
    ap.add_argument("--heldout", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--workers", type=int, default=min(16, os.cpu_count() or 1))
    ap.add_argument("--mask-p", type=float, default=0.15)
    ap.add_argument("--eval-every", type=int, default=2000)
    ap.add_argument("--eval-charts", type=int, default=20000)
    ap.add_argument("--limit-train", type=int, default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--small", action="store_true", help="tiny model, for tests")
    ap.add_argument("--oversample", type=int, default=0, metavar="TARGET",
                    help="repeat charts with rare yogas so each yoga is seen in about TARGET "
                         "charts an epoch (0: off)")
    ap.add_argument("--oversample-cap", type=int, default=50,
                    help="most times one chart is seen in an epoch")
    ap.add_argument("--moon-line", type=float, default=0.0, metavar="DEG",
                    help="also repeat charts with the Moon in the 2nd/12th from the Lagna and "
                         "within DEG of 90 deg from the Sun (0: off)")
    ap.add_argument("--moon-line-reps", type=int, default=4,
                    help="extra copies of each such chart an epoch")
    ap.add_argument("--extra-eval", type=Path, nargs="*", default=[],
                    help="more held-out folders, evaluated in full at the end (eval-<name>.json)")
    ap.add_argument("--init", type=Path,
                    help="start from this checkpoint's weights (those whose name and shape match)")
    ap.add_argument("--train-temporal", type=Path,
                    help="dated queries for the training charts (stage 2, ``temporal``)")
    ap.add_argument("--heldout-temporal", type=Path,
                    help="dated queries for the held-out charts (needed with --train-temporal)")
    ap.add_argument("--compile", action="store_true",
                    help="torch.compile the training step (about 1.7x faster on the GB10)")
    a = ap.parse_args(argv)

    torch.manual_seed(a.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = (torch.autocast("cuda", dtype=torch.bfloat16) if device.type == "cuda" else nullcontext())
    cfg = EncoderConfig(use_derived=False)
    if a.small:
        cfg = EncoderConfig(d=32, heads=2, layers=1, varga_layers=1, use_derived=False)
    a.out.mkdir(parents=True, exist_ok=True)

    meta, train_recs = synth.load(a.train)
    _, held = synth.load(a.heldout)
    if meta["rule_ids"] != list(synth.RULE_IDS):
        raise SystemExit("training data was made with another yoga rule set; regenerate it")
    if a.limit_train:
        train_recs = train_recs[: a.limit_train]
    extra, over = (oversample(train_recs, a.oversample, a.oversample_cap) if a.oversample
                   else (None, {}))
    if a.moon_line:
        ml, over["moon_line"] = moon_line(train_recs, a.moon_line, a.moon_line_reps)
        extra = ml if extra is None else np.concatenate([extra, ml])
    stage2 = a.train_temporal is not None
    if stage2 and a.heldout_temporal is None:
        raise SystemExit("--train-temporal needs --heldout-temporal")
    train_dates = temporal.load(a.train_temporal, len(train_recs))[1] if stage2 else None
    held_dates = temporal.load(a.heldout_temporal, len(held))[1] if stage2 else None
    ds = Batches(train_recs, a.batch, True, a.seed, cfg.use_derived, a.mask_p, extra, train_dates)
    held_ds = Batches(held, a.batch, False, 10_000 + a.seed, cfg.use_derived, a.mask_p,
                      dates=held_dates)
    kw = dict(batch_size=None, num_workers=a.workers, pin_memory=device.type == "cuda",
              persistent_workers=False, prefetch_factor=4 if a.workers else None)
    model = (StageTwoModel(cfg) if stage2 else PretrainModel(cfg)).to(device)
    init = load_matching(model, a.init) if a.init else None
    params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01,
                            fused=device.type == "cuda")
    fwd = torch.compile(model) if a.compile else model
    total = max(1, int(len(ds) * a.epochs))
    log = (a.out / "log.jsonl").open("a")
    (a.out / "config.json").write_text(json.dumps({
        "args": {k: str(v) for k, v in vars(a).items()}, "encoder": asdict(cfg), "params": params,
        "train_charts": len(train_recs), "heldout_charts": len(held), "data": meta,
        "oversampled": over, "epoch_charts": len(ds.items), "stage": 2 if stage2 else 1,
        "init": init,
        "torch": torch.__version__, "device": str(device)}, indent=1))
    print(f"{params / 1e6:.2f}M parameters, {len(train_recs)} charts, {total} steps on {device}")

    step, t0, last = 0, time.time(), {}
    while step < total:
        for batch in DataLoader(ds, **kw):
            b, tgt = to_device(batch, device)
            for g in opt.param_groups:
                g["lr"] = lr_at(step, total, a.lr)
            with amp:
                pred = fwd(b)
            losses = task_losses(pred, tgt)
            if stage2:
                losses.update(temporal_losses(pred, tgt))
            loss = total_loss(model, losses)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            step += 1
            if step % 100 == 0 or step == total:
                last = {"step": step, "loss": float(loss.detach()), "lr": opt.param_groups[0]["lr"],
                        "charts_per_s": step * a.batch / (time.time() - t0),
                        **{f"loss_{k}": float(v.detach()) for k, v in losses.items()}}
                log.write(json.dumps(last) + "\n")
                log.flush()
            if step % a.eval_every == 0 or step == total:
                ev = evaluate(model, DataLoader(held_ds, **kw), device, amp, a.eval_charts)
                rec = {"step": step, "hours": (time.time() - t0) / 3600,
                       "eval": {k: v for k, v in ev.items() if k != "per_yoga"},
                       "gates": model.encoder.gate_values()}
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print(json.dumps(rec))
                torch.save({"model": model.state_dict(), "encoder": asdict(cfg), "step": step,
                            "stage": 2 if stage2 else 1},
                           a.out / "checkpoint.pt")
            if step >= total:
                break
        ds.epoch += 1

    final = evaluate(model, DataLoader(held_ds, **kw), device, amp)
    (a.out / "eval.json").write_text(json.dumps(final, indent=1))
    print(json.dumps({k: v for k, v in final.items() if k != "per_yoga"}))
    for folder in a.extra_eval:
        _, recs = synth.load(folder)
        ev = evaluate(model, DataLoader(Batches(recs, a.batch, False, 20_000 + a.seed,
                                                cfg.use_derived, a.mask_p), **kw), device, amp)
        (a.out / f"eval-{folder.name}.json").write_text(json.dumps(ev, indent=1))
        print(folder.name, json.dumps({k: v for k, v in ev.items() if k != "per_yoga"}))
    return final


if __name__ == "__main__":
    main()
