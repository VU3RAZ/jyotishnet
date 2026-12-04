"""Transit verse cards (Phaladeepika ch. 26) and their engine rules."""

from datetime import datetime

import pytest

from jyotishnet_engine import classical, classical_transits as T
from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.classical_writer import FORBIDDEN, build_transit_prompt, check, month
from jyotishnet_engine.timeutil import BirthData
from jyotishnet_engine.transits import VEDHA

DATA = classical.load(T.RULES)


def test_one_card_per_planet_and_house():
    keys = [(c["when"]["planet"], c["when"]["house"]) for c in DATA["cards"]]
    assert len(keys) == len(set(keys)) == 108
    assert all(c["id"] == f"pd.26.{p}.{h}" for c, (p, h) in zip(DATA["cards"], keys))


def test_good_houses_agree_with_the_vedha_table():
    # verse 2 and the vedha table of transits.py (checked against JHora) list the same good houses;
    # the nodes are not in the vedha verses (transits.py follows JHora for them)
    for c in DATA["cards"]:
        p, h = c["when"]["planet"], c["when"]["house"]
        if p not in ("Ra", "Ke"):
            assert c["good"] == (h in VEDHA[p]), c["id"]


def test_reads_follow_the_house():
    for c in DATA["cards"]:
        assert {r["reads"] for r in c["results"]} <= ({"favours"} if c["good"] else {"against"}), c["id"]


def test_nothing_forbidden_can_be_shown():
    """Wording about illness, death, accidents or danger never reaches a reading."""
    for c in DATA["cards"]:
        for r in c["results"]:
            risky = FORBIDDEN.search(r["say"]) or any(w in r["say"] for w in ("danger", "fever", "funeral", "loss of children"))
            if risky and r["reads"] == "against":
                assert r["handling"] == "check_only" or "health" in r["topics"], (c["id"], r["say"])
        assert all(r["handling"] != "never" for r in c["results"])


@pytest.mark.parametrize("reads,dig,spoiled,bindus,w", [
    ("favours", "own", False, 2, 1.0), ("favours", "friend", False, 5, 1.0), ("favours", "friend", False, 4, 0.5),
    ("favours", "neutral", False, 3, 0.25), ("favours", "node", False, None, 0.5),
    ("against", "debilitated", True, 4, 1.0), ("against", "friend", False, 2, 1.0),
    ("against", "friend", False, 3, 0.5), ("against", "friend", False, 4, 0.25), ("against", "node", False, None, 0.5),
])
def test_weight(reads, dig, spoiled, bindus, w):
    assert T._weight(reads, dig, spoiled, bindus) == w


def _m(**kw):
    base = dict(card="pd.26.Sa.3", refs={}, planet="Sa", house=3, sign=0, good=True, dignity="friend", bindus=4,
                retrograde=False, entered="2026-01-01", leaves="2028-06-01", active_now=False,
                active_spans=[["2027-09-01", "2028-06-01"]], evidence=[])
    return T.TransitMatch(**(base | kw))


def test_acting_verse_25():
    assert T.acting(_m(), "2026-12-04") == "later"
    assert T.acting(_m(), "2028-07-01") == "past"
    assert T.acting(_m(active_spans=[]), "2026-12-04") == "never"
    assert T.acting(_m(active_now=True), "2026-12-04") == "now"


NATAL = build_chart(BirthData(datetime(1869, 10, 2, 7, 11), 21.64, 69.6, utc_offset_hours=4.65))
TRANSIT = build_chart(BirthData(datetime(2026, 12, 4, 12, 0), 21.64, 69.6, utc_offset_hours=5.5))


def test_match_on_a_date():
    ms = T.match(NATAL, TRANSIT)
    assert [m.planet for m in ms] == ["Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke"]
    sa = next(m for m in ms if m.planet == "Sa")
    assert (sa.card, sa.entered, sa.bindus) == ("pd.26.Sa.9", "2025-03-29", 7)   # Saturn in Pisces
    # 7 bindus: Saturn's bad results in the 9th are cancelled (verse 41)
    assert all(r.cancelled_by == "7 bindus (verse 41)" for r in sa.results)
    used = T.for_reading(ms, "2026-12-04")
    assert {u["planet"] for u in used} <= {"Ma", "Me", "Ve", "Sa", "Ra", "Ke"}            # acting now or later
    assert all(u["planet"] != "Mo" for u in used)
    assert {u["planet"] for u in T.for_reading(ms, "2026-12-04", timing="whole_stay")} >= {u["planet"] for u in used}


def test_prompt_dates_and_checker():
    used = [{"card": "pd.26.Sa.3", "say": "a position or employment", "topics": ["career"], "reads": "favours",
             "weight": 1.0, "planet": "Sa", "house": 3, "entered": "2026-01-10", "leaves": "2028-06-01",
             "active_now": False, "active_spans": [["2027-09-01", "2028-06-01"]]}]
    prompt, months = build_transit_prompt(used, "2026-12-04")
    assert "from January 2026 to June 2028" in prompt and "acts most from September 2027 to June 2028" in prompt
    assert month("2027-09-01") == "September 2027"
    ok = check("Employment comes, most of all from September 2027 [pd.26.Sa.3].", used, months)
    assert ok["problems"] == []
    bad = check("Employment comes in March 2027 [pd.26.Sa.3].", used, months)
    assert bad["problems"] == ["a date not in the transit facts (March 2027): Employment comes in March 2027 [pd.26.Sa.3]."]
