# SPDX-License-Identifier: AGPL-3.0-or-later
"""Birth-time stability of a chart's conclusions (M6; ``jyotishnet_engine.stability``)."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import jyotishnet_api.main as main
from jyotishnet_engine import BirthData, boundary_map
from jyotishnet_engine.constants import SHODASHAVARGA
from jyotishnet_engine.readings import reading
from jyotishnet_engine.stability import (K, RATING_WINDOW_MIN, chart_stability, offsets, vote,
                                         window_of)

PVR = BirthData(datetime(1970, 4, 4, 17, 50, 40), 16.1667, 81.1333, utc_offset_hours=5.5)
BIRTH = {"local_datetime": "1970-04-04T17:50:40", "latitude": 16.1667, "longitude": 81.1333,
         "utc_offset_hours": 5.5}


def test_offsets_and_windows():
    o = offsets(15.0)
    assert len(o) == K == 16 and o[0] == pytest.approx(-15 + 15 / 16) and sum(o) == pytest.approx(0)
    assert RATING_WINDOW_MIN == {"AA": 2.0, "A": 5.0, "B": 15.0, "C": 30.0}
    assert window_of("B") == 15 and window_of(None) == 30 and window_of("AA", 7) == 7
    with pytest.raises(ValueError):
        window_of("DD")


def test_vote_counts_against_the_shown_value():
    v = vote(3, [3, 3, 4, 5, 4, 3])
    assert v.count == 3 and v.others == {4: 2, 5: 1}
    assert v.to_dict() == {"value": 3, "count": 3, "others": {"4": 2, "5": 1}}
    assert "others" not in vote(1, [1, 1]).to_dict()


def test_lagna_votes_agree_with_the_boundary_map():
    st = chart_stability(PVR, 5.0, yogas=False)
    changes, _ = boundary_map(PVR, window_min=5.0, vargas=list(SHODASHAVARGA), track_moon=False,
                              track_special=False, track_pada=False)
    changed = {c.key for c in changes}
    for v, d in st["lagna"].items():
        assert d["count"] + sum(d.get("others", {}).values()) == K
        assert (d["count"] < K) == (f"D{v}.lagna" in changed), v
    # PVR's D10 Lagna changes sign about 0.1 min after the recorded time: half the window.
    assert st["lagna"]["10"]["count"] == 8 and st["lagna"]["1"]["count"] == K


def test_wider_window_is_never_more_stable_for_the_lagna():
    a, c = chart_stability(PVR, 2.0, yogas=False), chart_stability(PVR, 30.0, yogas=False)
    for v in ("1", "9", "60"):
        assert c["lagna"][v]["count"] <= a["lagna"][v]["count"]


def test_yogas_and_dignity_are_voted():
    st = chart_stability(PVR, 30.0)
    assert len(st["yogas"]) == 56 and all(isinstance(y["value"], bool) for y in st["yogas"].values())
    assert all(0 <= y["count"] <= K for y in st["yogas"].values())
    assert set(st["dignity"]) == {"Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke"}


def test_reading_factors_carry_their_count():
    r = reading(PVR, "career", stability_min=5)
    assert r.k == K and r.window_min == 5
    d10 = [f for f in r.factors if f.varga == 10]
    assert d10 and all(f.stability == 8 and f.uncertain for f in d10)
    assert all(f.stability == K and not f.uncertain for f in r.factors if f.role == "yoga")
    assert {s.factor: s.stability for s in r.sentences} == {f.key: f.stability for f in r.factors
                                                            if f.key in {s.factor for s in r.sentences}}
    off = reading(PVR, "career", stability_min=0)
    assert off.k is None and all(f.stability is None and not f.uncertain for f in off.factors)


def test_api():
    client = TestClient(main.app)
    d = client.post("/v1/stability", json={"birth": {**BIRTH, "rating": "A"}, "vargas": [1, 9, 10]}).json()
    assert d["rating"] == "A" and d["window_min"] == 5 and d["k"] == K
    assert set(d["lagna"]) == {"1", "9", "10"} and d["lagna"]["10"]["count"] == 8
    assert d["unstable"]["lagna"] == 1 and len(d["yogas"]) == 56
    assert client.post("/v1/stability", json={"birth": BIRTH, "vargas": [1]}).json()["window_min"] == 30
    assert client.post("/v1/stability", json={"birth": {**BIRTH, "rating": "D"}}).status_code == 422
    r = client.post("/v1/reading", json={"birth": {**BIRTH, "rating": "AA"}, "topic": "career"}).json()
    assert r["window_min"] == 2 and r["k"] == K and all("stability" in f for f in r["factors"])
