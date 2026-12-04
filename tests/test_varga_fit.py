# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which varga Lagna the life events support (``jyotishnet_engine.varga_fit``)."""

from datetime import date, datetime

from fastapi.testclient import TestClient

import jyotishnet_api.main as main
from jyotishnet_engine import DEFAULT_CONFIG, BirthData, build_chart, running, vimshottari
from jyotishnet_engine.btr import _event_jd, _links_in
from jyotishnet_engine.varga_fit import judged_in, varga_fit

PVR = BirthData(datetime(1970, 4, 4, 17, 50, 40), 16.1667, 81.1333, utc_offset_hours=5.5)
EVENTS = [("marriage", date(1995, 6, 1)), ("career", date(1993, 7, 1)), ("child", date(1999, 3, 1))]


def test_events_are_judged_in_their_governing_varga():
    assert list(judged_in(9)) == ["marriage"] and judged_in(9)["marriage"] == (7,)
    assert list(judged_in(10)) == ["career"] and list(judged_in(7)) == ["child"]
    assert set(judged_in(12)) == {"father_death", "mother_death"}
    assert "marriage" in judged_in(1) and "career" in judged_in(1)
    for v in (2, 27, 30, 40, 45, 60):           # no houses counted there
        assert judged_in(v) == {}


def test_options_cover_the_window():
    r = varga_fit(PVR, EVENTS, 15.0, shuffles=0)
    assert r["points"] == 121 and len(r["vargas"]) == 16 and len(r["offsets_min"]) == 121
    assert r["offsets_min"][0] == -15 and r["offsets_min"][60] == 0 and r["offsets_min"][-1] == 15
    for row in r["vargas"]:
        assert abs(sum(o["share"] for o in row["options"]) - 1) < 1e-3
        assert sum(o["recorded"] for o in row["options"]) == 1
        assert all(a <= b for o in row["options"] for a, b in o["spans"])
        assert len(row["signs"]) == len(row["scores"]) == 121
        for o in row["options"]:      # an option's score is the mean over its times
            sc = [x for x, sg in zip(row["scores"], row["signs"]) if sg == o["sign"]]
            assert abs(sum(sc) / len(sc) - o["score"]) < 1e-3
    d9 = next(x for x in r["vargas"] if x["varga"] == 9)
    assert d9["judged"] == ["marriage"] and d9["events"] == 1 and d9["max_score"] == 1.5
    assert len(d9["options"]) > 1                 # the D9 Lagna moves within ±15 min


def test_score_is_the_dasha_lords_links_in_that_varga():
    # A window too short for any Lagna to change: one option, scored at the recorded time.
    r = varga_fit(PVR, EVENTS, 0.001, shuffles=0)
    chart = build_chart(PVR)
    periods = vimshottari(chart.grahas["Mo"].longitude, chart.jd_ut, DEFAULT_CONFIG, levels=2)
    for row in r["vargas"]:
        assert len(row["options"]) == 1 and row["best"] is None   # nothing to choose between
        want = 0.0
        for etype, d in EVENTS:
            if etype in row["judged"]:
                md, ad = (p.lord for p in running(periods, _event_jd(PVR, d, DEFAULT_CONFIG))[:2])
                houses = judged_in(row["varga"])[etype]
                want += (1.0 if _links_in(chart, row["varga"], houses, ad) else 0.0) + \
                        (0.5 if _links_in(chart, row["varga"], houses, md) else 0.0)
        assert row["options"][0]["score"] == round(want, 3), row["varga"]


def test_significance_is_reported_and_repeatable():
    a = varga_fit(PVR, EVENTS, 30.0, shuffles=50)
    b = varga_fit(PVR, EVENTS, 30.0, shuffles=50)
    assert a == b
    d10 = next(x for x in a["vargas"] if x["varga"] == 10)
    sig = d10["significance"]
    assert sig["shuffles"] == 50 and 0 < sig["p_value"] <= 1
    assert sig["verdict"] in ("unlikely by chance", "weak", "no signal")
    d60 = next(x for x in a["vargas"] if x["varga"] == 60)
    assert d60["events"] == 0 and d60["significance"] is None and d60["best"] is None


def test_api():
    client = TestClient(main.app)
    birth = {"local_datetime": "1970-04-04T17:50:40", "latitude": 16.1667, "longitude": 81.1333,
             "utc_offset_hours": 5.5, "rating": "B"}
    r = client.post("/v1/btr/vargas", json={"birth": birth, "shuffles": 20,
                                             "events": [{"type": "marriage", "date": "1995-06-01"}]}).json()
    assert r["window_min"] == 15 and r["events"] == 1
    assert next(x for x in r["vargas"] if x["varga"] == 9)["significance"]["shuffles"] == 20
    assert client.post("/v1/btr/vargas", json={"birth": birth, "events": [{"type": "x", "date": "1995-06-01"}]}
                       ).status_code == 422


def test_wide_window_samples_each_minute():
    from jyotishnet_engine.varga_fit import varga_fit
    r = varga_fit(PVR, EVENTS, 120, shuffles=0, vargas=[1, 9])
    assert r["points"] == 241 and r["offsets_min"][0] == -120 and r["offsets_min"][120] == 0
