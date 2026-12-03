# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Dates in a life for the temporal encoder: dasha tokens and transit inputs agree with
the engine (``jyotishnet_model.temporal``)."""

import dataclasses
from datetime import timedelta

import numpy as np
import pytest

from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.config import DEFAULT_CONFIG
from jyotishnet_engine.constants import GRAHAS
from jyotishnet_engine.dasha import vimshottari
from jyotishnet_engine.transits import gochara, sade_sati_phase
from jyotishnet_model import synth, temporal


def test_dasha_tokens_match_the_engine():
    fixed = dataclasses.replace(DEFAULT_CONFIG, dasha_year_mode="fixed")
    lons = np.r_[0.0, 13.3333333333333, 200.0, np.random.default_rng(0).uniform(0, 360, 40)]
    tok = temporal.dasha_tokens(lons)
    for b, lon in enumerate(lons):
        mds = vimshottari(lon, 2451545.0, fixed, levels=2, span_years=250)[: temporal.N_MAHA]
        want = []
        for md in mds:
            want.append((md.lord, 0, md.start_years, md.end_years))
            want += [(ad.lord, 1, ad.start_years, ad.end_years) for ad in md.children]
        assert len(want) == temporal.T_DASHA
        for t, (lord, level, s, e) in enumerate(want):
            assert GRAHAS[tok["lord"][b, t]] == lord and tok["level"][b, t] == level
            assert tok["start"][b, t] == pytest.approx(s, abs=1e-9)
            assert tok["end"][b, t] == pytest.approx(e, abs=1e-9)


@pytest.fixture(scope="module")
def pairs():
    charts = synth.make_records(21, 0, 6)
    dates = np.stack([temporal.make_records(21, i, 2) for i in range(6)])
    return charts, dates


def test_running_dasha_matches_the_tokens(pairs):
    charts, dates = pairs
    tok = temporal.dasha_tokens(charts["lon"][:, 1])
    for b in range(len(charts)):
        for d in dates[b]:
            inside = (tok["start"][b] <= d["years"]) & (d["years"] < tok["end"][b])
            md = np.flatnonzero(inside & (tok["level"][b] == 0))
            ad = np.flatnonzero(inside & (tok["level"][b] == 1))
            assert len(md) == len(ad) == 1
            assert tok["lord"][b, md[0]] == d["run"][0] and tok["lord"][b, ad[0]] == d["run"][1]


def test_transit_inputs_and_labels_agree_with_gochara(pairs):
    charts, dates = pairs
    cfg = DEFAULT_CONFIG
    for b in range(len(charts)):
        birth = synth.sample_birth(21, b)
        natal = build_chart(birth, cfg, [1])
        for d in dates[b]:
            when = dataclasses.replace(birth, local_datetime=birth.local_datetime
                                       + timedelta(days=float(d["jd_ut"]) - natal.jd_ut))
            tr = build_chart(when, cfg, [1])
            g = gochara(natal, tr, cfg)
            f = temporal.featurize(charts[b:b + 1], d[None])
            s = 4 * len(temporal.FOURIER_K)
            for i, code in enumerate(GRAHAS):
                tp = g[code]
                assert f["t_cat"][0, i, 2] + 1 == tp.house_from_moon
                assert f["t_cat"][0, i, 1] + 1 == (tp.sign - natal.lagna.sign) % 12 + 1
                assert d["good"][i] == tp.good and d["obstructed"][i] == bool(tp.vedha_from)
                assert d["tara"][i] + 1 == tp.tara_number
                if i < 7:
                    assert f["t_cont"][0, i, s + 2] * 8 == pytest.approx(tp.av_score)
                    assert f["t_cont"][0, i, s + 3] * 56 == pytest.approx(tp.sav_score)
                    assert d["kakshya_good"][i] == tp.kakshya_good
                    k = f["t_kakshya"][0, i]
                    assert temporal.KAKSHYA_LORDS[k] == tp.kakshya
                    gave = [c for c, b in zip(temporal.KAKSHYA_LORDS, f["t_bindu"][0, i]) if b]
                    assert sorted(gave) == sorted(tp.bindu_from)
                    assert bool(f["t_bindu"][0, i, k]) == tp.kakshya_good
                else:
                    assert not f["t_bindu"][0, i].any()
            phase = sade_sati_phase(tr.grahas["Sa"].sign, natal.grahas["Mo"].sign)
            assert temporal.SATURN_PHASES[d["saturn_phase"]] == phase


def test_generate_and_load_keep_chart_order(tmp_path):
    synth.generate(tmp_path / "c", 6, 21, shard_size=4)
    temporal.generate(tmp_path / "c", tmp_path / "t", 2)
    _, charts = synth.load(tmp_path / "c")
    _, dates = temporal.load(tmp_path / "t")
    assert dates.shape == (6, 2)
    assert (dates["index"][:, 0] == charts["index"]).all() and (dates["q"][:, 1] == 1).all()


def test_stage_two_trains_from_a_stage_one_checkpoint(tmp_path):
    import json

    torch = pytest.importorskip("torch")

    from jyotishnet_model import train
    synth.generate(tmp_path / "train", n=16, seed=31, shard_size=8)
    synth.generate(tmp_path / "held", n=8, seed=32, shard_size=8)
    temporal.generate(tmp_path / "train", tmp_path / "train-t", 2)
    temporal.generate(tmp_path / "held", tmp_path / "held-t", 2)
    common = ["--train", str(tmp_path / "train"), "--heldout", str(tmp_path / "held"),
              "--batch", "8", "--workers", "0", "--eval-every", "2", "--small"]
    train.main(common + ["--out", str(tmp_path / "s1")])
    out = train.main(common + ["--out", str(tmp_path / "s2"), "--epochs", "2",
                               "--init", str(tmp_path / "s1" / "checkpoint.pt"),
                               "--train-temporal", str(tmp_path / "train-t"),
                               "--heldout-temporal", str(tmp_path / "held-t"),
                               "--extra-eval", str(tmp_path / "held")])
    for k in ("t_maha", "t_antar", "t_pratyantar", "t_transit_good", "t_tara", "t_dasha_mask",
              "t_date_exact"):
        assert 0.0 <= out[k] <= 1.0
    cfg = json.loads((tmp_path / "s2" / "config.json").read_text())
    assert cfg["stage"] == 2 and cfg["init"]["loaded"] > 0
    assert not any(k.startswith("encoder.") for k in cfg["init"]["skipped"])
    s1 = torch.load(tmp_path / "s1" / "checkpoint.pt")["model"]["log_var"]
    assert torch.load(tmp_path / "s2" / "checkpoint.pt")["model"]["log_var"].shape[0] == len(s1) + 4
    assert "t_maha" not in json.loads((tmp_path / "s2" / "eval-held.json").read_text())
