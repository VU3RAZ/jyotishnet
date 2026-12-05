"""Every general verse-card file: well formed, conditions valid, safety handling."""

import re
import sys
from pathlib import Path

import pytest

from jyotishnet_engine import classical
from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.classical_writer import CARD, FORBIDDEN
from jyotishnet_engine.readings import topics
from jyotishnet_engine.timeutil import BirthData
from jyotishnet_engine.yogas import Context, evaluate

sys.path.insert(0, str(Path(__file__).parent / "golden"))
from jhora_parser import parse  # noqa: E402

FILES = classical.rule_files("chart") + classical.rule_files("period")
GOLDEN = sorted((Path(__file__).parent / "golden" / "jhora").glob("*.txt"))[:12]
CTXS = [Context.from_chart(build_chart(BirthData(g.local, g.latitude, g.longitude, utc_offset_hours=g.utc_offset_hours)))
        for g in map(parse, GOLDEN)]
RISKY = re.compile(r"\b(danger|death|die|fever|funeral|illness|ill|disease|ailment|ailments|ailing|sores|"
                   r"accident|accidents|injury|short life|long life|span|loss of (?:a |the )?(?:child|children|father|mother|spouse|siblings))\b", re.I)


LORDS = ["Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke"]


def _contexts(data):
    """Chart cards: the golden contexts. Period cards: each with every Mahadasha lord
    (and the next lords as Antardasha, Pratyantar, Sookshma and Prana)."""
    if data.get("kind") != "period":
        return CTXS
    from dataclasses import replace
    return [replace(c, period={k: LORDS[(i + n) % 9] for n, k in enumerate(("MD", "AD", "PD", "SD", "PRD"))}
                    | {"MD_NO": i + 1}) for c in CTXS[:4] for i in range(9)]


@pytest.mark.parametrize("name", FILES)
def test_file(name):
    data = classical.load(name)
    known = set(topics()) | set(data.get("topic_names", {})) | {"longevity"}
    ids = [c["id"] for c in data["cards"]]
    assert len(ids) == len(set(ids)), "duplicate card ids"
    for c in data["cards"]:
        assert re.fullmatch(CARD, c["id"]), c["id"]
        assert re.fullmatch(r"\d+\.\d+(-\d+)?", str(c["verses"])), c["id"]
        assert c["id"].split(".")[1] == str(c["verses"]).split(".")[0], c["id"]   # card chapter = verse chapter
        assert c["title"] and c["results"], c["id"]
        for ctx in _contexts(data):            # every condition evaluates (no unknown predicate or key)
            evaluate(c["when"], ctx)
            for r in c["results"]:
                for k in ("if", "unless"):
                    if k in r:
                        evaluate(r[k], ctx)
        for r in c["results"]:
            assert set(r["topics"]) <= known, (c["id"], r["topics"])
            assert not re.search(r"\byoga\b", r["say"], re.I), (c["id"], "results describe effects, not yoga names")
            if r["reads"] == "against" and (RISKY.search(r["say"]) or FORBIDDEN.search(r["say"])):
                assert r["handling"] in ("check_only", "never") or "health" in r["topics"], (c["id"], r["say"])
            if r["handling"] == "show":
                assert not FORBIDDEN.search(r["say"]), (c["id"], r["say"])
