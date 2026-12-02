# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Training speed: the data loader and the GPU step, measured apart.

    python tools/bench_pretrain.py --data data/synth/heldout [--compile] [--loader]

The GPU step runs on a few real batches kept on the device, so it measures the model
alone. ``--loader`` also times the CPU side (featurising with the DataLoader workers).
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

from jyotishnet_model import synth, train
from jyotishnet_model.model import EncoderConfig, PretrainModel, task_losses, total_loss


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--compile", action="store_true")
    ap.add_argument("--loader", action="store_true")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--dropout", type=float, default=0.1)
    a = ap.parse_args()

    _, recs = synth.load(Path(a.data))
    recs = recs[: a.batch * 400]
    ds = train.Batches(recs, a.batch, True, 0, False, 0.15)
    if a.loader:
        dl = DataLoader(ds, batch_size=None, num_workers=a.workers, pin_memory=True,
                        prefetch_factor=4)
        it, n = iter(dl), 0
        next(it)
        t = time.perf_counter()
        for _ in range(40):
            n += len(next(it)["config_id"])
        print(f"loader: {n / (time.perf_counter() - t):.0f} charts/s with {a.workers} workers")

    dev = torch.device("cuda")
    model = PretrainModel(EncoderConfig(use_derived=False, dropout=a.dropout)).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4, fused=True)
    fwd = torch.compile(model) if a.compile else model
    batches = [train.to_device(b, dev) for b, _ in zip(iter(ds), range(4))]

    def step(i):
        b, tgt = batches[i % len(batches)]
        with torch.autocast("cuda", dtype=torch.bfloat16):
            pred = fwd(b)
        loss = total_loss(model, task_losses(pred, tgt))
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()

    for i in range(10):
        step(i)
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    t = time.perf_counter()
    for i in range(a.steps):
        step(i)
    torch.cuda.synchronize()
    dt = time.perf_counter() - t
    print(f"gpu step: {a.steps * a.batch / dt:.0f} charts/s, {1000 * dt / a.steps:.0f} ms/step, "
          f"peak {torch.cuda.max_memory_allocated() / 2**30:.1f} GiB")
    if a.profile:
        from torch.profiler import ProfilerActivity, profile
        with profile(activities=[ProfilerActivity.CUDA]) as p:
            for i in range(5):
                step(i)
            torch.cuda.synchronize()
        rows = sorted(p.key_averages(), key=lambda r: -r.self_device_time_total)
        tot = sum(r.self_device_time_total for r in rows)
        print(f"GPU time per step {tot / 5000:.0f} ms; top kernels (ms/step, calls/step):")
        for r in rows[:30]:
            print(f"{r.self_device_time_total / 5000:8.1f} {r.count / 5:5.0f}  {r.key[:110]}")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
