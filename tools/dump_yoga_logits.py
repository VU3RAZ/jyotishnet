# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Every chart's yoga logits from a checkpoint, for error analysis.

    python tools/dump_yoga_logits.py CHECKPOINT DATA OUT.npz [--seed 10000]

Writes ``index`` (record position in DATA), ``logit`` [n, R] and ``target`` [n, R], in
RULE_IDS order. The varga masking matches ``train.evaluate`` for the same seed.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

from jyotishnet_model import synth, train
from jyotishnet_model.model import EncoderConfig, PretrainModel


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("checkpoint")
    ap.add_argument("data")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=10_000)
    ap.add_argument("--batch", type=int, default=512)
    a = ap.parse_args()

    dev = torch.device("cuda")
    ck = torch.load(a.checkpoint, map_location=dev)
    model = PretrainModel(EncoderConfig(**ck["encoder"])).to(dev).eval()
    model.load_state_dict(ck["model"])
    _, recs = synth.load(Path(a.data))
    ds = train.Batches(recs, a.batch, False, a.seed, False, 0.15)
    # Unshuffled, batch b holds records [b*batch, (b+1)*batch); DataLoader keeps batch order.
    logits, targets = [], []
    with torch.no_grad():
        for batch in DataLoader(ds, batch_size=None, num_workers=12):
            b, tgt = train.to_device(batch, dev)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                logits.append(model(b)["yoga_present"].float().cpu())
            targets.append(tgt["yoga_present"].bool().cpu())
    logit = torch.cat(logits).numpy()
    target = torch.cat(targets).numpy()
    assert len(logit) == len(recs)
    assert (target == recs["yoga_present"].astype(bool)).all(), "batch order lost"
    np.savez_compressed(a.out, index=np.arange(len(recs)), logit=logit, target=target)
    print(a.out, len(recs), "charts,", int(((logit > 0) != target).sum()), "wrong decisions")


if __name__ == "__main__":
    main()
