# SPDX-License-Identifier: AGPL-3.0-or-later
"""The chart encoder, its heads and the training loop run end to end (small sizes)."""

import json

import pytest

torch = pytest.importorskip("torch")
np = pytest.importorskip("numpy")

from jyotishnet_model import graph, synth, train  # noqa: E402
from jyotishnet_model.model import (EncoderConfig, PretrainModel, mask_vargas,  # noqa: E402
                                    task_losses, total_loss)


@pytest.fixture(scope="module")
def recs():
    return synth.make_records(21, 0, 6)


def small(**kw):
    return EncoderConfig(d=32, heads=2, layers=2, varga_layers=1, **kw)


def test_forward_backward_and_full_size(recs):
    b = train.collate(recs, True, 0.5, np.random.default_rng(0))
    tgt = b.pop("targets")
    tgt["mask_varga"] = b["mask_varga"]
    b = mask_vargas(b, b.pop("mask_varga"))
    m = PretrainModel(small())
    pred = m(b)
    assert pred["yoga_present"].shape == (6, len(synth.RULE_IDS))
    assert pred["vsign"].shape == (6, len(synth.MODEL_VARGAS), 9, 12)
    loss = total_loss(m, task_losses(pred, tgt))
    loss.backward()
    assert torch.isfinite(loss)
    assert m.encoder.layers[0].free.grad is not None
    assert set(m.encoder.gate_values()) == {"dignity", "baladi", "jagradadi", "shadbala",
                                            "ashtakavarga", "moods"}
    full = sum(p.numel() for p in PretrainModel(EncoderConfig(use_derived=False)).encoder.parameters())
    assert 5e6 < full < 12e6        # the design's encoder budget (graph + varga attention)


def test_hidden_vargas_carry_no_position(recs):
    b = train.collate(recs, False, 0.0, np.random.default_rng(0))
    b.pop("targets")
    mask = torch.zeros(6, len(synth.MODEL_VARGAS), dtype=torch.bool)
    mask[:, 5] = True                                                # D9
    m = mask_vargas(b, mask)
    assert (m["cat"][:, 5, :, 1:] == torch.tensor(graph.CAT_SIZES[1:]) - 1).all()
    assert (m["cat"][:, 5, :, 0] == torch.arange(graph.N)).all()     # entity kept
    assert (m["cont"][:, 5] == 0).all() and (m["edges"][:, 5] == 0).all()
    assert torch.equal(m["cat"][:, 0], b["cat"][:, 0])               # D1 untouched
    # The model's output for a hidden varga does not depend on that varga's own data.
    model = PretrainModel(small(use_derived=False)).eval()
    b2 = dict(b)
    b2["cat"] = b["cat"].clone()
    b2["cat"][:, 5, :9, 1] = (b2["cat"][:, 5, :9, 1] + 3) % 12
    with torch.no_grad():
        p1 = model(mask_vargas(b, mask))["vsign"]
        p2 = model(mask_vargas(b2, mask))["vsign"]
    torch.testing.assert_close(p1, p2)


def test_training_runs_and_reports_the_gate(tmp_path):
    synth.generate(tmp_path / "train", n=24, seed=31, shard_size=12)
    synth.generate(tmp_path / "held", n=8, seed=32, shard_size=8)
    out = train.main(["--train", str(tmp_path / "train"), "--heldout", str(tmp_path / "held"),
                      "--out", str(tmp_path / "run"), "--epochs", "2", "--batch", "8",
                      "--workers", "0", "--eval-every", "3", "--small"])
    assert out["charts"] == 8 and 0.0 <= out["yoga"] <= 1.0
    assert out["gate_passed"] in (True, False)
    assert (tmp_path / "run" / "checkpoint.pt").exists()
    lines = [json.loads(x) for x in (tmp_path / "run" / "log.jsonl").read_text().splitlines()]
    assert any("eval" in x for x in lines)
    assert train.lr_at(0, 100, 1.0) == pytest.approx(0.5) and train.lr_at(99, 100, 1.0) < 0.01


def test_fused_biases_match_each_layer(recs):
    b = train.collate(recs, False, 0.0, np.random.default_rng(0))
    m = PretrainModel(small(use_derived=False)).encoder
    for layer in m.layers:
        torch.nn.init.normal_(layer.free)
    e = b["edges"][..., : graph.E - 1].float().flatten(0, 1)
    for layer, bias in zip(m.layers, m.biases(e)):
        want = layer.edge_bias(e).permute(0, 3, 1, 2) + layer.free
        torch.testing.assert_close(bias, want)


def test_oversample_repeats_charts_with_rare_yogas(recs):
    many = np.concatenate([recs] * 50)
    extra, report = train.oversample(many, target=200, cap=8)
    present = many["yoga_present"].astype(bool)
    n = present.sum(0)
    for i, rid in enumerate(synth.RULE_IDS):
        want = round(min(8, 200 / n[i])) if n[i] else 1
        if want > 1:                                  # each chart with it seen >= want times
            assert report[rid]["seen_per_epoch"] >= want * n[i]
    assert any(round(min(8, 200 / k)) > 1 for k in n if k)
    assert (np.bincount(extra, minlength=len(many)) <= 7).all()   # one chart at most cap times
    ds = train.Batches(many, 64, True, 0, False, 0.0, extra)
    assert len(ds.items) == len(many) + len(extra)


def test_moon_line_repeats_charts_near_the_benefic_line():
    recs = synth.make_records(21, 1, 200)
    extra, report = train.moon_line(recs, within=30.0, reps=3)
    picked = set(extra.tolist())
    assert report["extra"] == len(extra) == 3 * len(picked) and picked
    lon, su, mo, la = recs["lon"], *(synth.POINTS.index(p) for p in ("Su", "Mo", "La"))
    for i in range(len(recs)):
        arc = abs((lon[i, mo] - lon[i, su] + 180) % 360 - 180)
        house = (int(lon[i, mo] // 30) - int(lon[i, la] // 30)) % 12 + 1
        assert (i in picked) == (house in (2, 12) and abs(arc - 90) < 30)
    assert train.moon_line(recs, within=0.0, reps=3)[0].size == 0


def test_sav_by_house_is_rotated_into_sign_order():
    from jyotishnet_model.model import _rotate_to_signs
    by_house = torch.arange(12.0)[None].repeat(2, 1)            # value = house index
    out = _rotate_to_signs(by_house, torch.tensor([0, 3]))
    assert out[0].tolist() == list(range(12))
    assert out[1, 3] == 0 and out[1, 2] == 11                    # Lagna Cancer: Cancer is house 1

