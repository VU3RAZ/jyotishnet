# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic chart records (jyotishnet_model.synth) agree with the engine."""

import json

import pytest

np = pytest.importorskip("numpy")

from jyotishnet_engine.chart import build_chart  # noqa: E402
from jyotishnet_engine.constants import MODEL_VARGAS  # noqa: E402
from jyotishnet_engine.shadbala import shadbala  # noqa: E402
from jyotishnet_engine.yogas import find_yogas  # noqa: E402
from jyotishnet_model import synth  # noqa: E402


def test_sampling_is_reproducible_and_in_range():
    a = [synth.sample_birth(7, i) for i in range(200)]
    b = [synth.sample_birth(7, i) for i in range(200)]
    assert a == b
    assert synth.sample_birth(8, 0) != a[0]
    for x in a:
        assert abs(x.latitude) <= synth.MAX_ABS_LATITUDE
        assert -180 <= x.longitude <= 180
        assert 1900 <= x.local_datetime.year <= 2030


@pytest.mark.parametrize("index", range(6))
def test_record_matches_engine(index):
    rec = synth.make_record(3, index)
    birth = synth.sample_birth(3, index)
    chart = build_chart(birth, vargas=synth.MODEL_VARGAS)
    assert rec["jd_ut"] == chart.jd_ut
    pts = {**chart.grahas, "La": chart.lagna, **chart.special}
    for i, code in enumerate(synth.POINTS):
        assert rec["lon"][i] == pts[code].longitude
        for j, n in enumerate(MODEL_VARGAS):
            assert rec["vsign"][j, i] == pts[code].vargas[n]
            assert 0.0 <= rec["vdeg"][j, i] < 30.0
    # D1 degree within the sign is the longitude's own
    np.testing.assert_allclose(rec["vdeg"][0], rec["lon"] % 30, atol=1e-4)
    s = shadbala(chart, birth)
    for i, code in enumerate(synth.SEVEN):
        assert rec["shadbala"][i, -1] == pytest.approx(s[code].total, rel=1e-6)
    present = {y.id for y in find_yogas(chart) if y.present}
    got = {synth.RULE_IDS[k] for k in np.flatnonzero(rec["yoga_present"])}
    assert got == present
    assert rec["sav"].sum() == 337


def test_generate_writes_resumable_shards(tmp_path):
    paths = synth.generate(tmp_path, n=7, seed=5, shard_size=3)
    assert [p.name for p in paths] == ["shard-00000.npz", "shard-00001.npz", "shard-00002.npz"]
    meta, recs = synth.load(tmp_path)
    assert meta["n"] == 7 and meta["rule_ids"] == list(synth.RULE_IDS)
    assert list(recs["index"]) == list(range(7))
    assert recs[4] == synth.make_record(5, 4)
    mtime = paths[0].stat().st_mtime_ns
    synth.generate(tmp_path, n=7, seed=5, shard_size=3)        # resume: nothing redone
    assert paths[0].stat().st_mtime_ns == mtime
    with pytest.raises(SystemExit):
        synth.generate(tmp_path, n=7, seed=6, shard_size=3)    # other settings refused
    assert json.loads((tmp_path / "manifest.json").read_text())["seed"] == 5


def test_generate_keeps_only_charts_with_the_named_yogas(tmp_path):
    rule = synth.RULE_IDS[0]
    synth.generate(tmp_path / "rare", n=12, seed=41, shard_size=6, keep=(rule,))
    meta, recs = synth.load(tmp_path / "rare")
    assert meta["keep_only_with"] == [rule]
    assert recs["yoga_present"][:, 0].all()
    every = synth.make_records(41, 0, 12)
    assert len(recs) == int(every["yoga_present"][:, 0].sum())
