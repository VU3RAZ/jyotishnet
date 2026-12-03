# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""The chart encoder and its pretraining heads (design doc: Layer 2, Final specification).

- Feature embeddings: one table per categorical field plus a projection of the
  continuous features, a varga-ID embedding and a school embedding, summed (d = 256).
- Derived branch (dignity, Shadbala, Ashtakavarga, avasthas) blended in through one
  sigmoid gate per feature group; the gate values are logged (``gate_values``).
- Zodiac graph encoder: 6 pre-norm transformer layers, 8 heads, run on every varga graph
  with shared weights. Attention from node i to node j gets a learned bias per edge type
  and head, plus a free bias per node pair and head initialised at zero. In training each
  classical edge type is dropped for a chart with probability ``edge_dropout``.
- Cross-varga attention: each node attends over its 13 varga copies (2 layers); the D1
  copy is the natal node.
- Pooling to the chart embedding z.

Pretraining heads (targets from Layer 0): yogas present and cancelled, Shadbala parts per
graha, BAV per graha and SAV per sign, D1 dignity per graha, Baladi and Jagradadi
avasthas, and the sign of each graha in hidden vargas (``mask_vargas``: whole varga
graphs other than D1 are hidden and placed from the rest, the design's self-supervised
masked prediction). Pretraining runs on the raw branch (``use_derived=False``) because
the derived features are among the targets. Kala bala needs the weekday and the year,
month and hora lords, which positions alone do not give, so Shadbala is tracked as a
regression error, not part of the agreement gate.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import torch
from torch import Tensor, nn
from torch.nn.attention import SDPBackend, sdpa_kernel

from . import graph
from .synth import BALADI, DIGNITIES, JAGRADADI, RULE_IDS, SHADBALA_PARTS

DERIVED_GROUPS = {          # derived branch: slices of ``derived`` and fields of ``dcat``
    "shadbala": slice(0, 7), "ashtakavarga": slice(7, 9), "moods": slice(9, graph.DERIVED_WIDTH),
}


@dataclass
class EncoderConfig:
    d: int = 256
    heads: int = 8
    layers: int = 6
    ffn_mult: int = 4
    dropout: float = 0.1
    edge_dropout: float = 0.15
    varga_layers: int = 2
    n_vargas: int = 13
    n_configs: int = 8
    use_derived: bool = True
    n_rules: int = len(RULE_IDS)
    extra: dict = field(default_factory=dict)


class GraphAttentionLayer(nn.Module):
    def __init__(self, c: EncoderConfig):
        super().__init__()
        self.h, self.dk = c.heads, c.d // c.heads
        self.ln1, self.ln2 = nn.LayerNorm(c.d), nn.LayerNorm(c.d)
        self.qkv = nn.Linear(c.d, 3 * c.d)
        self.out = nn.Linear(c.d, c.d)
        self.edge_bias = nn.Linear(graph.E - 1, c.heads, bias=False)   # classical types
        self.free = nn.Parameter(torch.zeros(c.heads, graph.N, graph.N))
        self.ffn = nn.Sequential(nn.Linear(c.d, c.ffn_mult * c.d), nn.GELU(),
                                 nn.Linear(c.ffn_mult * c.d, c.d))
        self.drop = nn.Dropout(c.dropout)
        self.p = c.dropout

    def forward(self, x: Tensor, bias: Tensor) -> Tensor:
        # x [G, N, d]; bias [G, h, N, N]: this layer's attention bias (``ChartEncoder.biases``)
        G, N, d = x.shape
        q, k, v = self.qkv(self.ln1(x)).view(G, N, 3, self.h, self.dk).permute(2, 0, 3, 1, 4)
        # Written out rather than SDPA: with a float mask on 25-node graphs SDPA's
        # backward runs fp32 batched matmuls; this way they stay in bf16.
        s = (q @ k.transpose(-1, -2)) * self.dk ** -0.5 + bias.to(q.dtype)
        w = torch.softmax(s.float(), dim=-1).to(q.dtype)
        a = nn.functional.dropout(w, self.p, self.training) @ v
        x = x + self.drop(self.out(a.transpose(1, 2).reshape(G, N, d)))
        return x + self.drop(self.ffn(self.ln2(x)))


NA = torch.tensor([s - 1 for s in graph.CAT_SIZES])     # "not applicable" index per field


def mask_vargas(batch: dict[str, Tensor], mask: Tensor) -> dict[str, Tensor]:
    """Hide whole varga graphs (``mask`` [B, V] bool, never D1): every position of their
    nodes, the signs on their houses, their derived features and their edges. The model
    must then place the grahas in those vargas from the other vargas."""
    out = dict(batch)
    m = mask[:, :, None, None]
    na = NA.to(batch["cat"].device, batch["cat"].dtype)
    hidden = na.clone()
    hidden[0] = -1                                       # keep the entity id
    cat = batch["cat"]
    out["cat"] = torch.where(m & (hidden >= 0), na, cat)
    out["cont"] = batch["cont"] * ~m
    out["edges"] = batch["edges"] * ~mask[:, :, None, None, None]
    if "derived" in batch:
        dna = torch.tensor([s - 1 for s in graph.DCAT_SIZES], device=cat.device, dtype=cat.dtype)
        out["dcat"] = torch.where(m, dna, batch["dcat"])
        out["derived"] = batch["derived"] * ~m
    out["mask_varga"] = mask
    return out


class ChartEncoder(nn.Module):
    def __init__(self, c: EncoderConfig | None = None):
        super().__init__()
        c = self.config = c or EncoderConfig()
        self.cat = nn.ModuleList(nn.Embedding(n, c.d) for n in graph.CAT_SIZES)
        self.cont = nn.Linear(graph.CONT_WIDTH, c.d)
        self.varga = nn.Embedding(c.n_vargas, c.d)
        self.school = nn.Embedding(c.n_configs, c.d)
        if c.use_derived:
            self.dcat = nn.ModuleList(nn.Embedding(n, c.d) for n in graph.DCAT_SIZES)
            self.dgroups = nn.ModuleDict({k: nn.Linear(s.stop - s.start, c.d)
                                          for k, s in DERIVED_GROUPS.items()})
            names = list(graph.DCAT_FIELDS) + list(DERIVED_GROUPS)
            self.gate_names = names
            self.gate_logits = nn.Parameter(torch.zeros(len(names)))
        self.layers = nn.ModuleList(GraphAttentionLayer(c) for _ in range(c.layers))
        self.varga_attn = nn.TransformerEncoder(
            nn.TransformerEncoderLayer(c.d, c.heads, c.ffn_mult * c.d, c.dropout,
                                       activation="gelu", batch_first=True, norm_first=True),
            c.varga_layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(c.d)
        self.pool = nn.Linear(c.d, 1)

    def gate_values(self) -> dict[str, float]:
        if not self.config.use_derived:
            return {}
        return dict(zip(self.gate_names, torch.sigmoid(self.gate_logits).tolist()))

    def biases(self, e: Tensor) -> list[Tensor]:
        """Every layer's attention bias [G, h, N, N] from the edges [G, N, N, E-1] in one
        pass: edge-type bias per head plus the free pair bias. Reading the large edge
        tensor once instead of once per layer is what matters on a bandwidth-bound GPU."""
        w = torch.cat([layer.edge_bias.weight for layer in self.layers])   # [L*h, E-1]
        free = torch.cat([layer.free for layer in self.layers])           # [L*h, N, N]
        dev = e.device.type
        dt = torch.get_autocast_dtype(dev) if torch.is_autocast_enabled(dev) else e.dtype
        G, N = e.shape[:2]
        b = (e.to(dt).view(G * N * N, -1) @ w.to(dt).t()).view(G, N, N, -1).permute(0, 3, 1, 2)
        b = b + free.to(dt)
        return list(b.split(self.config.heads, dim=1))

    def forward(self, batch: dict[str, Tensor]) -> tuple[Tensor, Tensor]:
        """Natal nodes [B, N, d] and chart embedding z [B, d]; also keeps the per-varga
        node states after cross-varga attention [B, V, N, d] as ``self.last_varga_nodes``."""
        c = self.config
        cat, cont, edges = batch["cat"].long(), batch["cont"], batch["edges"]
        B, V, N, _ = cat.shape
        x = sum(emb(cat[..., i]) for i, emb in enumerate(self.cat)) + self.cont(cont)
        x = x + self.varga.weight[:V][None, :, None]
        x = x + self.school(batch["config_id"].long())[:, None, None]
        if c.use_derived and "derived" in batch:
            g = torch.sigmoid(self.gate_logits)
            dcat = batch["dcat"].long()
            parts = [emb(dcat[..., i]) for i, emb in enumerate(self.dcat)]
            parts += [lin(batch["derived"][..., s]) for (k, s), lin
                      in zip(DERIVED_GROUPS.items(), self.dgroups.values())]
            x = x + sum(g[i] * p for i, p in enumerate(parts))
        e = edges[..., : graph.E - 1].to(x.dtype)                    # the free type is learned
        if self.training and c.edge_dropout > 0:
            keep = torch.rand(B, 1, 1, 1, graph.E - 1, device=e.device) >= c.edge_dropout
            e = e * keep
        if torch.is_autocast_enabled(x.device.type):
            # Keep the residual stream in the autocast dtype (bf16): it halves the memory
            # traffic of every elementwise and normalisation kernel.
            x = x.to(torch.get_autocast_dtype(x.device.type))
        h = x.reshape(B * V, N, c.d)
        biases = self.biases(e.reshape(B * V, N, N, graph.E - 1))
        for layer, bias in zip(self.layers, biases):
            h = layer(h, bias)
        h = h.view(B, V, N, c.d)
        # Sequences of 13 vargas are far too short for the flash kernels; the plain
        # attention path is about 5x faster here (and torch.compile fuses it).
        with sdpa_kernel([SDPBackend.MATH]):
            hv = self.varga_attn(h.permute(0, 2, 1, 3).reshape(B * N, V, c.d))
        hv = self.norm(hv.view(B, N, V, c.d))
        self.last_varga_nodes = hv.permute(0, 2, 1, 3)               # [B, V, N, d]
        natal = hv[:, :, 0]                                          # the D1 copy
        w = torch.softmax(self.pool(natal).squeeze(-1), dim=-1)
        z = (w[..., None] * natal).sum(1)
        return natal, z


def _mlp(d_in: int, d_out: int, hidden: int = 256) -> nn.Sequential:
    return nn.Sequential(nn.Linear(d_in, hidden), nn.GELU(), nn.Linear(hidden, d_out))


class PretrainModel(nn.Module):
    """Encoder + stage-1 heads. ``forward`` returns a dict of predictions."""

    TASKS = ("yoga", "shadbala", "bav", "sav", "dignity", "baladi", "jagradadi", "vsign")

    def __init__(self, c: EncoderConfig | None = None):
        super().__init__()
        self.encoder = ChartEncoder(c)
        d, R = self.encoder.config.d, self.encoder.config.n_rules
        self.yoga = _mlp(d, 2 * R, 512)
        self.shadbala = _mlp(d, len(SHADBALA_PARTS))
        self.bav = _mlp(d, 12)
        self.sav = _mlp(d, 1)
        self.dignity = _mlp(d, len(DIGNITIES))
        self.baladi = _mlp(d, len(BALADI))
        self.jagradadi = _mlp(d, len(JAGRADADI))
        self.vsign = _mlp(d, 12)
        # Uncertainty weighting (Kendall et al., 2018): one log-variance per task.
        self.log_var = nn.Parameter(torch.zeros(len(self.TASKS)))

    @staticmethod
    def _by_sign(by_house: Tensor, batch: dict[str, Tensor]) -> Tensor:
        return _rotate_to_signs(by_house, batch["cat"][:, 0, graph.L0, 1].long())  # D1 Lagna

    def forward(self, batch: dict[str, Tensor]) -> dict[str, Tensor]:
        natal, z = self.encoder(batch)
        return self.heads(natal, z, batch)

    def heads(self, natal: Tensor, z: Tensor, batch: dict[str, Tensor]) -> dict[str, Tensor]:
        R = self.encoder.config.n_rules
        g = natal[:, : graph.N_GRAHA]
        yoga = self.yoga(z).view(-1, 2, R)
        varga_grahas = self.encoder.last_varga_nodes[:, :, : graph.N_GRAHA]
        return {
            "yoga_present": yoga[:, 0], "yoga_cancelled": yoga[:, 1],
            "shadbala": self.shadbala(g[:, :7]),                     # [B, 7, 7] rupas
            "bav": self.bav(g[:, :7]),                               # [B, 7, 12]
            "sav": self._by_sign(self.sav(natal[:, graph.B0:]).squeeze(-1), batch),  # [B, 12]
            "dignity": self.dignity(g),                              # [B, 9, 8]
            "baladi": self.baladi(g), "jagradadi": self.jagradadi(g),
            "vsign": self.vsign(varga_grahas),                       # [B, V, 9, 12]
        }


def _rotate_to_signs(by_house: Tensor, lagna_sign: Tensor) -> Tensor:
    """[B, 12] values per D1 bhava (house 1..12) -> per sign (Aries..Pisces): sign s is
    house (s - Lagna) + 1 under whole-sign houses."""
    idx = (torch.arange(12, device=by_house.device) - lagna_sign[:, None]) % 12
    return by_house.gather(1, idx)


def targets(records) -> dict[str, Tensor]:
    """Stage-1 targets from synthetic records (numpy structured array)."""
    t = torch.from_numpy
    return {
        "yoga_present": t(records["yoga_present"].astype("float32")),
        "yoga_cancelled": t(records["yoga_cancelled"].astype("float32")),
        "shadbala": t(records["shadbala"] / 60.0).float(),
        "bav": t(records["bav"].astype("float32")),
        "sav": t(records["sav"].astype("float32")) / 10.0,
        "dignity": t(records["dignity"].astype("int64")),
        "baladi": t(records["baladi"].astype("int64")),
        "jagradadi": t(records["jagradadi"].astype("int64")),
        "vsign": t(records["vsign"][:, :, : graph.N_GRAHA].astype("int64")),
    }


def task_losses(pred: dict[str, Tensor], tgt: dict[str, Tensor]) -> dict[str, Tensor]:
    bce = nn.functional.binary_cross_entropy_with_logits
    ce = lambda p, y: nn.functional.cross_entropy(p.flatten(0, -2).float(), y.flatten())  # noqa: E731
    mse = lambda p, y: nn.functional.smooth_l1_loss(p.float(), y)                         # noqa: E731
    # A yoga's "cancelled" counts only where the yoga is present.
    present = tgt["yoga_present"]
    canc = bce(pred["yoga_cancelled"].float(), tgt["yoga_cancelled"], reduction="none")
    return {
        "yoga": bce(pred["yoga_present"].float(), present)
                + (canc * present).sum() / present.sum().clamp(min=1),
        "shadbala": mse(pred["shadbala"], tgt["shadbala"]),
        "bav": mse(pred["bav"], tgt["bav"]),
        "sav": mse(pred["sav"], tgt["sav"]),
        "dignity": ce(pred["dignity"][:, :7], tgt["dignity"][:, :7]),
        "baladi": ce(pred["baladi"], tgt["baladi"]),
        "jagradadi": ce(pred["jagradadi"], tgt["jagradadi"]),
        "vsign": _masked_ce(pred["vsign"], tgt["vsign"], tgt.get("mask_varga")),
    }


def _masked_ce(p: Tensor, y: Tensor, mask: Tensor | None) -> Tensor:
    """Varga placement: cross-entropy over the grahas of hidden vargas only."""
    if mask is None or not mask.any():
        return p.sum() * 0.0
    return nn.functional.cross_entropy(p[mask].flatten(0, -2).float(), y[mask].flatten())


def total_loss(model: PretrainModel, losses: dict[str, Tensor]) -> Tensor:
    s = model.log_var
    return sum(torch.exp(-s[i]) * losses[k] + s[i] for i, k in enumerate(model.TASKS))


@torch.no_grad()
def agreement(pred: dict[str, Tensor], tgt: dict[str, Tensor]) -> dict[str, Tensor]:
    """Counts for agreement with the engine: (correct, total) per task."""
    def acc(p, y):
        return (p.argmax(-1) == y).sum(), torch.tensor(y.numel())
    yp = (pred["yoga_present"] > 0).float()
    yc = (pred["yoga_cancelled"] > 0).float()
    present = tgt["yoga_present"]
    yoga_ok = (yp == present) & ((present == 0) | (yc == tgt["yoga_cancelled"]))
    return {
        "yoga": (yoga_ok.sum(), torch.tensor(yoga_ok.numel())),
        "yoga_chart_exact": (yoga_ok.all(-1).sum(), torch.tensor(yoga_ok.shape[0])),
        "dignity": acc(pred["dignity"][:, :7], tgt["dignity"][:, :7]),
        "baladi": acc(pred["baladi"], tgt["baladi"]),
        "jagradadi": acc(pred["jagradadi"], tgt["jagradadi"]),
        "vsign": acc(pred["vsign"][tgt["mask_varga"]], tgt["vsign"][tgt["mask_varga"]]),
        "bav": ((pred["bav"].round() == tgt["bav"]).sum(), torch.tensor(tgt["bav"].numel())),
        "shadbala_abs_err_rupas": ((pred["shadbala"] - tgt["shadbala"]).abs().sum(),
                                   torch.tensor(tgt["shadbala"].numel())),
    }
