# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""The temporal encoder and its stage-2 pretraining heads (design doc: Layer 2 "Temporal
encoder" and "Fusion"; Training curriculum, stage 2).

Tokens (``jyotishnet_model.temporal.featurize``):

- one query token: its age, time2vec-encoded;
- 9 transit tokens: the transiting graha, its houses from the natal Lagna and Moon, its
  nakshatra, its longitude relative to the natal Lagna and Moon, motion and Ashtakavarga
  transit scores, its kakshya and natal prastara row for the transit sign, plus the
  graha's own natal node;
- 100 dasha tokens (10 mahadashas, each with its 9 antardashas): lord, level, start and
  end, and the query's place relative to them (time from the start, time to the end, the
  elapsed fraction), all time2vec-encoded. Each dasha token reads its lord's natal
  embedding across all 13 vargas by attention (a learned query per level).

Four layers of self-attention over the 110 tokens, each followed by cross-attention to
the natal nodes (the design's fusion of the natal and temporal streams), give the
time-specific embedding z_t (the query token's output).

Stage-2 heads, all labelled by Layer 0 (``temporal.make_records``): the running maha,
antar and pratyantar lord; for each transiting graha whether it is in a good house from
the natal Moon, whether that is obstructed (vedha), its tara and, for the seven, whether
its kakshya lord gave a bindu; Saturn's phase from the Moon; and masked dasha lords
(15% of the dasha tokens have their lord hidden and are placed from the rest).

Time2vec runs in float32: ages reach 100 years and the fastest features resolve weeks,
which bf16 cannot hold.
"""

from __future__ import annotations

import math

import torch
from torch import Tensor, nn

from . import graph
from .model import EncoderConfig, PretrainModel, _mlp
from .temporal import N_KAKSHYA, SATURN_PHASES, T_DASHA, TRANSIT_CONT

N_LORD = 9


class Time2Vec(nn.Module):
    """time2vec (Kazemi et al., 2019): a linear term and k-1 periodic terms of a time in
    years, projected to d. Periods start log-spaced from 2 weeks to 300 years."""

    def __init__(self, d: int, k: int = 32):
        super().__init__()
        periods = torch.logspace(math.log10(0.04), math.log10(300.0), k - 1)
        self.w = nn.Parameter(torch.cat([torch.tensor([1 / 120.0]), 2 * math.pi / periods]))
        self.b = nn.Parameter(torch.rand(k) * 2 * math.pi)
        self.proj = nn.Linear(k, d)

    def forward(self, t: Tensor) -> Tensor:
        with torch.autocast(t.device.type, enabled=False):
            v = t.float()[..., None] * self.w.float() + self.b.float()
            v = torch.cat([v[..., :1], torch.sin(v[..., 1:])], -1)
        return self.proj(v)


class TemporalEncoder(nn.Module):
    def __init__(self, c: EncoderConfig, layers: int = 4):
        super().__init__()
        d = c.d
        self.lord = nn.Embedding(N_LORD + 1, d)                    # last: masked
        self.level = nn.Embedding(2, d)
        self.kind = nn.Embedding(3, d)                             # query, transit, dasha
        self.t_start, self.t_end, self.t_since, self.t_until, self.t_query = (
            Time2Vec(d) for _ in range(5))
        self.frac = nn.Linear(1, d)
        # Each dasha token reads its lord across the vargas: one learned query per level.
        self.lord_q = nn.Parameter(torch.randn(2, d) / math.sqrt(d))
        self.lord_k, self.lord_v = nn.Linear(d, d), nn.Linear(d, d)
        self.t_cat = nn.ModuleList(nn.Embedding(n, d) for n in (9, 12, 12, 27))
        self.t_cont = nn.Linear(TRANSIT_CONT, d)
        self.t_natal = nn.Linear(d, d)
        # Kakshya and the natal prastara row (added after pretrain-6): zero at the start,
        # so a model loaded from an earlier checkpoint starts out unchanged.
        self.t_kakshya = nn.Embedding(N_KAKSHYA, d)
        self.t_bindu = nn.Linear(N_KAKSHYA, d)
        for p in (self.t_kakshya.weight, self.t_bindu.weight, self.t_bindu.bias):
            nn.init.zeros_(p)
        self.query = nn.Parameter(torch.zeros(d))
        self.layers = nn.TransformerDecoder(
            nn.TransformerDecoderLayer(d, c.heads, c.ffn_mult * d, c.dropout, activation="gelu",
                                       batch_first=True, norm_first=True), layers)
        self.norm = nn.LayerNorm(d)

    def forward(self, batch: dict[str, Tensor], natal: Tensor, varga_nodes: Tensor) -> Tensor:
        """Token states [B, 1 + 9 + 100, d]: the query (z_t), transits, dashas."""
        B, d = natal.shape[0], natal.shape[-1]
        lord, level = batch["d_lord"].long(), batch["d_level"].long()
        masked = batch.get("d_mask")
        start, end, q = batch["d_start"], batch["d_end"], batch["q_years"][:, None]
        # Lord summaries [B, 2 levels, 9 lords, d] by attention over the lord's 13 vargas.
        g = varga_nodes[:, :, : graph.N_GRAHA]                    # [B, V, 9, d]
        k, v = self.lord_k(g), self.lord_v(g)
        w = torch.einsum("ld,bvgd->blgv", self.lord_q.to(k.dtype), k) / math.sqrt(d)
        summ = torch.einsum("blgv,bvgd->blgd", torch.softmax(w.float(), -1).to(v.dtype), v)
        lord_natal = summ.reshape(B, 2 * N_LORD, d).gather(
            1, (level * N_LORD + lord)[..., None].expand(-1, -1, d))
        shown = lord
        if masked is not None:
            lord_natal = lord_natal * ~masked[..., None]
            shown = torch.where(masked, N_LORD, lord)
        span = (end - start).clamp(min=1e-6)
        dasha = (self.lord(shown) + self.level(level) + lord_natal
                 + self.t_start(start) + self.t_end(end)
                 + self.t_since(q - start) + self.t_until(end - q)
                 + self.frac(((q - start) / span).clamp(-1, 2)[..., None]))
        tc = batch["t_cat"].long()
        transit = (sum(emb(tc[..., i]) for i, emb in enumerate(self.t_cat))
                   + self.t_cont(batch["t_cont"]) + self.t_natal(natal[:, : graph.N_GRAHA])
                   + self.t_kakshya(batch["t_kakshya"].long()) + self.t_bindu(batch["t_bindu"]))
        query = (self.query + self.t_query(batch["q_years"]))[:, None]
        x = torch.cat([query, transit.to(query.dtype), dasha.to(query.dtype)], 1)
        kinds = torch.cat([torch.zeros(1), torch.ones(9), torch.full((T_DASHA,), 2)]).long()
        x = x + self.kind(kinds.to(x.device))
        if torch.is_autocast_enabled(x.device.type):
            x = x.to(torch.get_autocast_dtype(x.device.type))
        return self.norm(self.layers(x, natal.to(x.dtype)))


class StageTwoModel(PretrainModel):
    """The stage-1 model plus the temporal encoder and its heads. Batches without dated
    queries (``d_lord`` absent) give the stage-1 outputs only."""

    TASKS = PretrainModel.TASKS + ("dasha", "transit", "saturn", "dasha_mask")

    def __init__(self, c: EncoderConfig | None = None, temporal_layers: int = 4):
        super().__init__(c)
        d = self.encoder.config.d
        self.temporal = TemporalEncoder(self.encoder.config, temporal_layers)
        self.run = _mlp(d, 3 * N_LORD)
        self.saturn = _mlp(d, len(SATURN_PHASES))
        self.transit = _mlp(d, 3 + 9)                          # good, vedha, kakshya, tara
        self.dasha_lord = _mlp(d, N_LORD)

    def forward(self, batch: dict[str, Tensor]) -> dict[str, Tensor]:
        natal, z = self.encoder(batch)
        out = self.heads(natal, z, batch)
        if "d_lord" not in batch:
            return out
        h = self.temporal(batch, natal, self.encoder.last_varga_nodes)
        zt, tr, da = h[:, 0], h[:, 1:10], h[:, 10:]
        t = self.transit(tr)
        out.update({
            "run": self.run(zt).view(-1, 3, N_LORD), "saturn_phase": self.saturn(zt),
            "good": t[..., 0], "obstructed": t[..., 1], "kakshya_good": t[:, :7, 2],
            "tara": t[..., 3:], "dasha_lord": self.dasha_lord(da),
        })
        return out


def temporal_losses(pred: dict[str, Tensor], tgt: dict[str, Tensor]) -> dict[str, Tensor]:
    bce = nn.functional.binary_cross_entropy_with_logits
    ce = lambda p, y: nn.functional.cross_entropy(p.flatten(0, -2).float(), y.flatten())  # noqa: E731
    m = tgt["d_mask"]
    return {
        "dasha": ce(pred["run"], tgt["run"]),
        "transit": (bce(pred["good"].float(), tgt["good"])
                    + bce(pred["obstructed"].float(), tgt["obstructed"])
                    + bce(pred["kakshya_good"].float(), tgt["kakshya_good"])
                    + ce(pred["tara"], tgt["tara"])),
        "saturn": ce(pred["saturn_phase"], tgt["saturn_phase"]),
        "dasha_mask": (ce(pred["dasha_lord"][m], tgt["d_lord"][m]) if m.any()
                       else pred["dasha_lord"].sum() * 0.0),
    }


@torch.no_grad()
def temporal_agreement(pred: dict[str, Tensor], tgt: dict[str, Tensor]) -> dict[str, tuple]:
    def acc(p, y):
        return (p.argmax(-1) == y).sum(), torch.tensor(y.numel())

    def bin_acc(p, y):
        return ((p > 0).float() == y).sum(), torch.tensor(y.numel())
    m = tgt["d_mask"]
    run_ok = pred["run"].argmax(-1) == tgt["run"]
    date_ok = (run_ok.all(-1) & ((pred["good"] > 0).float() == tgt["good"]).all(-1)
               & ((pred["obstructed"] > 0).float() == tgt["obstructed"]).all(-1)
               & (pred["tara"].argmax(-1) == tgt["tara"]).all(-1)
               & ((pred["kakshya_good"] > 0).float() == tgt["kakshya_good"]).all(-1)
               & (pred["saturn_phase"].argmax(-1) == tgt["saturn_phase"]))
    return {
        "maha": (run_ok[:, 0].sum(), torch.tensor(len(run_ok))),
        "antar": (run_ok[:, 1].sum(), torch.tensor(len(run_ok))),
        "pratyantar": (run_ok[:, 2].sum(), torch.tensor(len(run_ok))),
        "transit_good": bin_acc(pred["good"], tgt["good"]),
        "vedha": bin_acc(pred["obstructed"], tgt["obstructed"]),
        "tara": acc(pred["tara"], tgt["tara"]),
        "kakshya": bin_acc(pred["kakshya_good"], tgt["kakshya_good"]),
        "saturn_phase": acc(pred["saturn_phase"], tgt["saturn_phase"]),
        "dasha_mask": acc(pred["dasha_lord"][m], tgt["d_lord"][m]),
        "date_exact": (date_ok.sum(), torch.tensor(len(date_ok))),
    }
