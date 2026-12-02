# SPDX-License-Identifier: AGPL-3.0-or-later
"""Chart graphs (jyotishnet_model.graph) agree with the engine's own chart."""

import random

import pytest

np = pytest.importorskip("numpy")

from jyotishnet_engine.chart import build_chart  # noqa: E402
from jyotishnet_engine.constants import GRAHAS, MODEL_VARGAS  # noqa: E402
from jyotishnet_engine.dignity import dignity  # noqa: E402
from jyotishnet_model import graph, synth  # noqa: E402

B0 = graph.B0


@pytest.fixture(scope="module")
def batch():
    recs = synth.make_records(11, 0, 8)
    charts = [build_chart(synth.sample_birth(11, i), vargas=MODEL_VARGAS) for i in range(8)]
    return recs, charts, graph.featurize(recs)


def test_shapes_and_types(batch):
    _, _, f = batch
    V, N = len(MODEL_VARGAS), graph.N
    assert f["cat"].shape == (8, V, N, len(graph.CAT_FIELDS))
    assert f["cont"].shape == (8, V, N, graph.CONT_WIDTH) and f["cont"].dtype == np.float32
    assert f["dcat"].shape == (8, V, N, len(graph.DCAT_FIELDS))
    assert f["derived"].shape == (8, V, N, graph.DERIVED_WIDTH)
    assert f["edges"].shape == (8, V, N, N, graph.E) and f["edges"].dtype == np.float16
    for key, sizes in (("cat", graph.CAT_SIZES), ("dcat", graph.DCAT_SIZES)):
        assert (f[key] >= 0).all() and (f[key] < np.array(sizes)).all()
    assert np.isfinite(f["cont"]).all() and np.isfinite(f["derived"]).all()
    assert "derived" not in graph.featurize(batch[0][:2], with_derived=False)


def test_d1_graph_matches_the_engine(batch):
    recs, charts, f = batch
    for b, chart in enumerate(charts):
        cat, e = f["cat"][b, 0], f["edges"][b, 0].astype(np.float32)
        lagna = chart.lagna.sign
        assert cat[graph.L0, 1] == lagna and cat[graph.L0, 2] == 0
        assert f["cont"][b, 0, graph.L0, 0] == pytest.approx(0.0, abs=1e-6)   # Lagna at 0 deg
        for i, g in enumerate(GRAHAS):
            p = chart.grahas[g]
            assert cat[i, 1] == p.sign and cat[i, 2] == p.house - 1
            assert e[i, B0 + p.house - 1, 4] == 1                              # occupancy
            assert e[i, GRAHAS.index(p.nakshatra_lord), 5] == 1
            aspected = {B0 + h - 1 for h in p.aspects_houses}
            got = set(np.flatnonzero(e[i, B0:, 0] + e[i, B0:, 1]) + B0)
            assert got == aspected
            ruled = {B0 + h - 1 for h, lord in chart.house_lords.items() if lord == g}
            assert set(np.flatnonzero(e[i, B0:, 3]) + B0) == ruled
            assert f["dcat"][b, 0, i, 0] == synth.DIGNITIES.index(p.dignity)
        for h in range(12):                              # bhava h carries the h-th sign
            assert cat[B0 + h, 1] == (lagna + h) % 12 and cat[B0 + h, 2] == h


def test_varga_houses_follow_the_varga_lagna(batch):
    _, charts, f = batch
    j = MODEL_VARGAS.index(9)
    for b, chart in enumerate(charts):
        d9 = chart.varga_chart(9)
        for i, g in enumerate(GRAHAS):
            assert f["cat"][b, j, i, 1] == d9["grahas"][g]["sign"]
            assert f["cat"][b, j, i, 2] == d9["grahas"][g]["house"] - 1


def test_conjunction_and_parivartana_are_symmetric(batch):
    e = batch[2]["edges"].astype(np.float32)
    for t in (2, 6):
        np.testing.assert_array_equal(e[..., t], np.swapaxes(e[..., t], 2, 3))
    assert (e[..., 2] <= 1).all() and (e[..., 2] >= 0).all()


def test_dignity_table_matches_the_engine():
    rng = random.Random(4)
    for _ in range(5000):
        g, lon = rng.choice(GRAHAS), rng.uniform(0, 360)
        s = int(lon // 30)
        got = graph._DIG[GRAHAS.index(g), s, int(lon - s * 30)]
        assert synth.DIGNITIES[got] == dignity(g, lon)


def test_speed(benchmark=None):
    import time
    recs = synth.make_records(12, 0, 64)
    t = time.perf_counter()
    graph.featurize(recs)
    assert (time.perf_counter() - t) / 64 < 0.01        # well under 10 ms a chart


def test_elongation_from_the_sun_gives_the_moons_nature():
    from jyotishnet_engine.yogas import Context
    recs = synth.make_records(12, 0, 40)
    f = graph.featurize(recs, with_derived=False)
    s0 = 2 * len(graph.FOURIER_K) + 4
    ks = len(graph.SUN_K)
    sin1, cos1 = f["cont"][:, 0, :9, s0], f["cont"][:, 0, :9, s0 + ks]
    assert np.allclose(sin1[:, 0], 0, atol=1e-6) and np.allclose(cos1[:, 0], 1)   # the Sun itself
    assert (f["cont"][:, :, graph.L0:, s0:] == 0).all()                           # grahas only
    for b in range(40):
        chart = build_chart(synth.sample_birth(12, b))
        benefic = Context.from_chart(chart).moon_benefic                # at least 90 deg from the Sun
        assert benefic == (cos1[b, 1] <= 0)
