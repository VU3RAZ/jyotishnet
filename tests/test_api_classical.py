"""API: classical verse cards (/v1/classical) and the LLM-written reading (/v1/classical/reading)."""

import json

import pytest
from fastapi.testclient import TestClient

from jyotishnet_api.main import app
from jyotishnet_engine import classical

client = TestClient(app)
BIRTH = {"birth": {"local_datetime": "1869-10-02T07:11:00", "latitude": 21.64, "longitude": 69.6,
                   "utc_offset_hours": 4.65}}


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    """A made-up corpus file in the private-corpus layout (no text of any book)."""
    (tmp_path / "bphs").mkdir()
    rows = [{"id": "santhanam:24.1", "label": "1", "text": "made-up translation", "notes": "",
             "sanskrit": "कल्पितम् ॥ 1 ॥"}]
    (tmp_path / "bphs" / "bphs.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
    monkeypatch.setenv("JYOTISHNET_CORPUS", str(tmp_path))
    classical._verses.cache_clear()
    yield
    classical._verses.cache_clear()


def test_reader_view_shows_only_shown_results(corpus):
    d = client.post("/v1/classical", json=BIRTH).json()
    assert d["status"] == "draft" and d["source"]["editions"] == {"santhanam": 24, "jha": 25}
    assert {r["handling"] for m in d["matches"] for r in m["results"]} == {"show"}
    assert d["technical_topics"] == ["health"]
    first = next(m for m in d["matches"] if m["card"] == "bphs.24.1")
    assert first["verse"]["translation"] == "made-up translation" and d["corpus"] is True


def test_astrologer_view_adds_sensitive_never_the_child_sex(corpus):
    d = client.post("/v1/classical", json={**BIRTH, "astrologer": True}).json()
    handlings = {r["handling"] for m in d["matches"] for r in m["results"]}
    assert "sensitive" in handlings and "never" not in handlings


def test_without_corpus_no_verses(tmp_path, monkeypatch):
    monkeypatch.setenv("JYOTISHNET_CORPUS", str(tmp_path))
    classical._verses.cache_clear()
    d = client.post("/v1/classical", json=BIRTH).json()
    assert d["corpus"] is False and all(m["verse"] is None for m in d["matches"])
    classical._verses.cache_clear()


def test_reading_uses_the_model_and_checks(monkeypatch):
    import jyotishnet_engine.classical_writer as w

    def fake_ask(endpoint, system, user, timeout=900, max_tokens=4096):
        card = user.split("\n- bphs.")[1].split(" |")[0] if "\n- bphs." in user else "24.1"
        return f"## Topic\nThe texts indicate it [bphs.{card}].", {"seconds": 0.1}
    monkeypatch.setattr(w, "ask", fake_ask)
    d = client.post("/v1/classical/reading", json=BIRTH).json()
    assert d["text"].startswith("## Topic") and d["check"]["sentences"] == 1


def test_reading_model_unreachable(monkeypatch):
    monkeypatch.setenv("JYOTISHNET_LLM_URL", "http://127.0.0.1:9/v1")
    r = client.post("/v1/classical/reading", json=BIRTH)
    assert r.status_code == 503 and "not reachable" in r.json()["detail"]


TRANSIT = {**BIRTH, "transit": {"local_datetime": "2026-12-04T12:00:00", "latitude": 21.64, "longitude": 69.6,
                                "utc_offset_hours": 5.5}}


def test_transit_cards():
    d = client.post("/v1/classical/transits", json=TRANSIT).json()
    assert d["date"] == "2026-12-04" and d["source"]["editions"] == {"kapoor": 26}
    assert [m["planet"] for m in d["matches"]] == ["Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke"]
    assert {m["acting"] for m in d["matches"]} <= {"now", "later", "past", "never"}
    assert {r["handling"] for m in d["matches"] for r in m["results"]} == {"show"}
    assert d["topic_names"]["travel"] == "Journeys"
    more = client.post("/v1/classical/transits", json={**TRANSIT, "astrologer": True}).json()
    assert "check_only" in {r["handling"] for m in more["matches"] for r in m["results"]}


def test_transit_reading_checks_dates(monkeypatch):
    import jyotishnet_engine.classical_writer as w

    def fake_ask(endpoint, system, user, timeout=900, max_tokens=4096):
        assert "Transits on 2026-12-04" in user and "Month YYYY" in system
        card = user.split("\n- pd.")[1].split(" |")[0]
        return f"## Topic\nThe texts indicate it in March 2031 [pd.{card}].", {"seconds": 0.1}
    monkeypatch.setattr(w, "ask", fake_ask)
    d = client.post("/v1/classical/transits/reading", json={**TRANSIT, "timing": "whole_stay"}).json()
    assert any(p.startswith("a date not in the transit facts (March 2031)") for p in d["check"]["problems"])
