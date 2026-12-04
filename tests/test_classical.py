"""Classical verse cards (BPHS lords in houses) and their matching against a chart."""

import yaml

from jyotishnet_engine import classical
from jyotishnet_engine.readings import topics
from jyotishnet_engine.yogas import Context

# Aries Lagna. Su Leo, Mo Cancer (malefic: 30 deg behind the Sun), Ma Capricorn (exalted),
# Me Virgo, Ju Cancer, Ve Leo, Sa Libra, Ra Aquarius, Ke Leo.
CTX = Context.from_signs(0, {"Su": 4, "Mo": 3, "Ma": 9, "Me": 5, "Ju": 3, "Ve": 4, "Sa": 6, "Ra": 10},
                         moon_benefic=False)


def by_card(ms):
    return {m.card: m for m in ms}


def test_every_lord_in_every_house_once():
    cards = classical.load()["cards"]
    pairs = sorted((c["when"]["lord_of"], c["when"]["in_house"]) for c in cards)
    assert pairs == [(h, n) for h in range(1, 13) for n in range(1, 13)]
    # card id = verse: the 1st lord's 12 verses, then the 2nd lord's ...
    for c in cards:
        h, n = c["when"]["lord_of"], c["when"]["in_house"]
        assert c["id"] == f"bphs.24.{(h - 1) * 12 + n}"


def test_topics_and_values_are_known():
    known = set(topics()) | {"longevity"}
    for c in classical.load()["cards"]:
        for r in c["results"]:
            assert set(r["topics"]) <= known, (c["id"], r["topics"])
            if "longevity" in r["topics"]:
                assert r["handling"] == "check_only"


def test_sex_of_a_child_is_never_shown():
    never = [(c["id"], r["say"]) for c in classical.load()["cards"] for r in c["results"]
             if r["handling"] == "never"]
    assert [i for i, _ in never] == ["bphs.24.75", "bphs.24.83"]


def test_match_refs_strength_and_evidence():
    ms = by_card(classical.match(CTX))
    m = ms["bphs.24.10"]  # Mars, 1st lord, exalted in the 10th
    assert (m.lord, m.lord_of, m.in_house, m.strength) == ("Ma", 1, 10, "full")
    assert m.refs == {"santhanam": "24.10", "jha": "25.10"}
    assert all(r.weight == 1.0 for r in m.results)
    assert ms["bphs.24.17"].strength == "middling"  # Venus in Leo
    assert "Ma rules the 1st house and is in the 10th" in m.evidence[0]


def test_card_unless_benefic_aspect():
    # Mars is also the 8th lord in the 10th, but Jupiter (Cancer) aspects Capricorn: verse 94 says
    # the evils do not mature.
    assert "bphs.24.94" not in by_card(classical.match(CTX))
    no_jupiter = Context.from_signs(0, {"Su": 4, "Mo": 3, "Ma": 9, "Me": 5, "Ju": 2, "Ve": 4, "Sa": 6, "Ra": 10},
                                    moon_benefic=False)
    assert "bphs.24.94" in by_card(classical.match(no_jupiter))


def test_conditions_on_results():
    # Libra Lagna: Venus (benefic) rules the 1st, in the 7th (Aries) -> wandering, not the spouse's life
    ctx = Context.from_signs(6, {"Su": 2, "Mo": 8, "Ma": 4, "Me": 2, "Ju": 10, "Ve": 0, "Sa": 11, "Ra": 3})
    says = [r.say for r in by_card(classical.match(ctx))["bphs.24.7"].results]
    assert says == ["wandering, want and low spirits"]
    # Aries Lagna: Mars (malefic) in Libra -> the check-only result about the spouse
    ctx = Context.from_signs(0, {"Su": 2, "Mo": 8, "Ma": 6, "Me": 2, "Ju": 10, "Ve": 1, "Sa": 11, "Ra": 3})
    r = by_card(classical.match(ctx))["bphs.24.7"].results
    assert [(x.say, x.handling) for x in r] == [("the spouse may not live long", "check_only")]


def test_both_influences_give_the_mixed_outcome():
    # Sun (5th lord) in Leo with Venus (benefic) and Ketu (malefic): verse 53's two outcomes balance
    says = [r.say for r in by_card(classical.match(CTX))["bphs.24.53"].results]
    assert len(says) == 1 and says[0].startswith("both benefic and malefic")


def test_dual_lordship_opposites_cancel():
    ms = by_card(classical.match(CTX))  # Jupiter rules the 9th and 12th, in the 4th
    good, bad = ms["bphs.24.100"].results, ms["bphs.24.136"].results
    assert good[0].cancelled_by == "bphs.24.136" and bad[1].cancelled_by == "bphs.24.100"
    assert good[1].cancelled_by is None  # wealth: no opposite reading in verse 136
    used = classical.for_reading(classical.match(CTX))
    assert not any(u["say"].startswith("houses, vehicles") for u in used)
    assert any(u["say"] == "wealth of every kind" for u in used)


def test_for_reading_keeps_shown_results_only():
    allowed = {(c["id"], r["say"]) for c in classical.load()["cards"] for r in c["results"]
               if r.get("handling", "show") == "show"}
    for u in classical.for_reading(classical.match(CTX)):
        assert (u["card"], u["say"]) in allowed


def test_rule_file_is_draft_and_cites_editions():
    data = yaml.safe_load((classical.RULES / "bphs_24_bhavesha.yaml").read_text())
    assert data["status"] == "draft"
    assert data["source"]["editions"] == {"santhanam": 24, "jha": 25}


def test_technical_only_topics_get_no_text():
    # Libra Lagna, Venus in Libra: verse 1 "good health" (health, personality) is left out
    ctx = Context.from_signs(6, {"Su": 2, "Mo": 8, "Ma": 4, "Me": 2, "Ju": 10, "Ve": 6, "Sa": 11, "Ra": 3})
    used = [u for u in classical.for_reading(classical.match(ctx)) if u["card"] == "bphs.24.1"]
    assert [u["say"] for u in used] == ["intelligent but restless"]
