"""Checker of the LLM-written classical reading (jyotishnet_engine.classical_writer)."""

from jyotishnet_engine import classical_writer as T

USED = [{"card": "bphs.24.10", "say": "self-earned wealth"}, {"card": "bphs.24.97", "say": "learned"}]


def test_clean_reading_passes():
    text = ("## Career direction\nThe texts indicate honour from those in power [bphs.24.10]. "
            "The native tends to be learned [bphs.24.97].")
    r = T.check(text, USED)
    assert r["problems"] == [] and r["sentences"] == 2 and r["coverage"] == 1.0


def test_missing_and_foreign_citations():
    r = T.check("Wealth comes by effort. Fame grows [bphs.24.58].", USED)
    assert any(p.startswith("no citation") for p in r["problems"])
    assert "cites a card that did not match: bphs.24.58" in r["problems"]
    assert r["uncited"] == ["bphs.24.10", "bphs.24.97"]


def test_forbidden_content():
    r = T.check("A long life and two sons are indicated [bphs.24.10].", USED)
    assert any("forbidden" in p and "sons" in p for p in r["problems"])
    assert not T.check("A person of learning [bphs.24.97].", USED)["problems"]  # "person" is not "son"


def test_weight_must_be_kept():
    used = [{"card": "bphs.24.10", "say": "x", "weight": 1.0}, {"card": "bphs.24.97", "say": "y", "weight": 0.5}]
    ok = T.check("Honour is indicated [bphs.24.10]. To a moderate degree, learned [bphs.24.97].", used)
    assert ok["problems"] == []
    bad = T.check("To a moderate degree, honour [bphs.24.10]. Learned [bphs.24.97].", used)
    assert [p.split(":")[0] for p in bad["problems"]] == ["weight full stated as half", "weight half stated as full"]


def test_no_talk_about_the_instructions():
    r = T.check("Honour is indicated, plainly, as the statement has full weight [bphs.24.10].", USED)
    assert any(p.startswith("writes about the instructions ['statement', 'weight']") for p in r["problems"])
