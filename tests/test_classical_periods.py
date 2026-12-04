"""Period cards (effects of the running Vimshottari dasas, BPHS 47): matching and API."""

import sys
from pathlib import Path

import swisseph as swe
from fastapi.testclient import TestClient

from jyotishnet_api.main import app
from jyotishnet_engine import classical
from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.classical_writer import build_period_prompt, check
from jyotishnet_engine.timeutil import BirthData

sys.path.insert(0, str(Path(__file__).parent / "golden"))
from jhora_parser import parse  # noqa: E402

client = TestClient(app)
G = parse(str(Path(__file__).parent / "golden" / "jhora" / "pandit_b_v_raman.txt"))
CHART = build_chart(BirthData(G.local, G.latitude, G.longitude, utc_offset_hours=G.utc_offset_hours))
JD = swe.julday(2026, 12, 4, 12.0)


def test_running_periods_match_the_dasa_engine():
    per = classical.running_periods(CHART, JD)
    assert (per["md"], per["ad"]) == ("Mo", "Sa")
    assert per["md_from"] <= "2026-12-04" < per["md_to"] and per["ad_from"] <= "2026-12-04" < per["ad_to"]


def test_only_cards_of_the_running_mahadasha_hold():
    ms = classical.match_period(CHART, JD)
    assert ms and all(m.period["md"] == "Mo" for m in ms)
    titles = [m.title for m in ms if m.card not in ("bphs.47.5a", "bphs.47.5b")]
    assert titles and all(t.startswith("Moon Mahadasha") for t in titles)
    assert all(m.evidence for m in ms)


def test_period_prompt_names_the_periods_and_checker_allows_their_months():
    used = classical.for_reading(classical.match_period(CHART, JD))
    per = used[0]["period"]
    prompt, months = build_period_prompt(used, per)
    assert "Mahadasha of Moon" in prompt and "Antardasha of Saturn" in prompt
    card = used[0]["card"]
    ok = check(f"The Moon period runs from {sorted(months)[0]}, and the texts indicate gains [{card}].", used, months)
    assert not any("month" in p.lower() or "date" in p.lower() for p in ok["problems"])
    bad = check(f"Expect gains in March 1999 [{card}].", used, months)
    assert bad["problems"]
    opened = check(f"The Moon Mahadasha runs from {per['md_from'][:4]}. The texts indicate gains [{card}].", used, months, opening=True)
    assert not any(p.startswith("no citation") for p in opened["problems"])
    later = check(f"The texts indicate gains [{card}]. The Moon Mahadasha runs on.", used, months, opening=True)
    assert any(p.startswith("no citation") for p in later["problems"])


def test_api_periods_and_empty_reading():
    birth = {"local_datetime": G.local.isoformat(), "latitude": G.latitude, "longitude": G.longitude,
             "utc_offset_hours": G.utc_offset_hours}
    d = client.post("/v1/classical/periods", json={"birth": birth, "on": "2026-12-04"}).json()
    assert d["periods"]["md"] == "Mo" and d["status"] == "draft"
    assert {r["handling"] for m in d["matches"] for r in m["results"]} <= {"show"}
    r = client.post("/v1/classical/periods/reading", json={"birth": birth, "on": "2026-12-04", "topic": "no_such_topic"}).json()
    assert r["empty"] is True and r["periods"]["ad"] == "Sa"
    assert client.post("/v1/classical/periods", json={"birth": birth, "on": "1900-01-01"}).status_code == 422
    late = client.post("/v1/classical/periods", json={"birth": birth, "on": "2099-01-01"}).json()   # past the 120 years
    assert late["periods"] is None and late["matches"] == []
