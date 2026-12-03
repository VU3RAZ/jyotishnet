# SPDX-License-Identifier: AGPL-3.0-or-later
"""The birth-window ensemble: times, stability and calibration (``jyotishnet_model.ensemble``)."""

import json

import numpy as np
import pytest

from jyotishnet_model import ensemble, synth


def test_offsets_cover_the_window_evenly():
    o = ensemble.offsets(15.0)
    assert len(o) == 16 and o[0] == pytest.approx(-15 + 15 / 16) and o[-1] == pytest.approx(15 - 15 / 16)
    assert np.allclose(np.diff(o), 30 / 16) and o.mean() == pytest.approx(0)
    t = ensemble.true_offsets(50, 3, 5.0, 100)
    assert (np.abs(t) <= 5).all() and np.array_equal(t, ensemble.true_offsets(50, 3, 5.0, 100))


def test_records_are_the_chart_moved_in_time():
    recs = ensemble.make_records(50, 0, 30.0, k=4, t=2)
    base = synth.make_record(50, 0)
    shifts = np.r_[ensemble.offsets(30.0, 4), ensemble.true_offsets(50, 0, 30.0, 2)]
    assert np.allclose((recs["jd_ut"] - base["jd_ut"]) * 1440, shifts, atol=1e-3)
    assert (recs["index"] == 0).all() and (recs["latitude"] == base["latitude"]).all()


def test_stability_and_calibration():
    votes = np.array([[0, 0, 0, 1], [2, 2, 2, 2]])[..., None]     # [N=2, K=4, 1]
    truth = np.array([[0, 1], [2, 2]])[..., None]
    count, agree = ensemble.stability(votes, truth, 3)
    assert count.ravel().tolist() == [3, 4] and agree.ravel().tolist() == [0.5, 1.0]
    cal = ensemble.calibration(count, agree, k=4)
    assert cal["ece"] == pytest.approx((abs(0.75 - 0.5) + 0) / 2)
    assert cal["share_unstable"] == 0.5 and cal["flip_rate"] == pytest.approx(0.25)
    assert [r["stability"] for r in cal["table"]] == ["3/4", "4/4"]


def test_generate_and_evaluate_the_engine(tmp_path):
    ensemble.generate(tmp_path, n=4, k=4, t=4, ratings=("A", "C"), shard=2, workers=1)
    out = ensemble.evaluate(tmp_path)
    assert set(out) == {"data", "A", "C"}
    rep = out["C"]["engine"]
    assert {"lagna_D1", "lagna_D60", "grahas_D9", "yogas", "dignity"} <= set(rep)
    assert all(0 <= v["ece"] <= 1 for v in rep.values())
    # Fine vargas flip more than D1 over the same window.
    assert rep["lagna_D60"]["share_unstable"] >= rep["lagna_D1"]["share_unstable"]
    assert json.loads((tmp_path / "manifest.json").read_text())["k"] == 4


def test_model_votes_from_a_checkpoint(tmp_path):
    pytest.importorskip("torch")
    from jyotishnet_model import train
    synth.generate(tmp_path / "train", n=8, seed=31, shard_size=8)
    synth.generate(tmp_path / "held", n=4, seed=32, shard_size=4)
    train.main(["--train", str(tmp_path / "train"), "--heldout", str(tmp_path / "held"),
                "--out", str(tmp_path / "run"), "--epochs", "1", "--batch", "4",
                "--workers", "0", "--small"])
    recs = np.stack([ensemble.make_records(50, i, 5.0, k=3, t=2) for i in range(2)])
    rep = ensemble.model_report(recs, 3, tmp_path / "run" / "checkpoint.pt")
    assert set(rep) == {"yogas", "dignity"}
    assert sum(r["n"] for r in rep["yogas"]["table"]) == 2 * len(synth.RULE_IDS)
