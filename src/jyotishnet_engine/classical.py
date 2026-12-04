"""Classical verse cards matched against a chart (interpretation engine, pilot).

A verse card (rules/classical/*.yaml) holds a condition the engine evaluates and the
verse's results in our own words, with the reading topics they bear on and how each
may be shown. This module finds the cards that hold for a chart; it writes no prose.
The LLM step (tools/classical_reading.py) turns the matched results into a reading
that cites the cards, and its output is checked against them.

BPHS, "Effects of the bhava lords", verses 145-148 (Santhanam 24, Jha 25):
  - a result counts in full, half or a quarter as the lord's strength is full, middling
    or little; by default strength is read from dignity (exalted, moolatrikona or own:
    full; debilitated: a quarter; otherwise half);
  - a planet ruling two houses gives the results of both lordships; where the two
    lordships read opposite ways on the same topic, both are cancelled.
Status: draft, as the cards.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .chart import Chart
from .yogas import Context

RULES = Path(__file__).parent / "rules" / "classical"
HANDLING = ("show", "sensitive", "check_only", "never")
READS = ("favours", "against", "mixed")
STRENGTH_WEIGHT = {"full": 1.0, "middling": 0.5, "little": 0.25}


@dataclass
class Result:
    say: str
    topics: list[str]
    reads: str
    handling: str
    weight: float
    cancelled_by: str | None = None


@dataclass
class Match:
    card: str                  # bphs.24.13
    refs: dict[str, str]       # {"santhanam": "24.13", "jha": "25.13"}
    lord: str
    lord_of: int
    in_house: int
    strength: str              # full | middling | little
    evidence: list[str]
    results: list[Result] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@lru_cache(maxsize=None)
def load(name: str = "bphs_24_bhavesha") -> dict:
    data = yaml.safe_load((RULES / f"{name}.yaml").read_text(encoding="utf-8"))
    for c in data["cards"]:
        for r in c["results"]:
            r.setdefault("handling", "show")
            if r["handling"] not in HANDLING or r["reads"] not in READS:
                raise ValueError(f"{c['id']}: bad handling or reads in {r}")
    return data


def _refs(card_id: str, editions: dict) -> dict[str, str]:
    verse = card_id.rsplit(".", 1)[1]
    return {ed: f"{ch}.{verse}" for ed, ch in editions.items()}


def strength(ctx: Context, p: str) -> str:
    d = ctx.dignity(p)
    if d in ("exalted", "moolatrikona", "own"):
        return "full"
    if d == "debilitated":
        return "little"
    return "middling"


def _group(ctx: Context, spec: str) -> list[str]:
    if spec in ("malefic", "benefic"):
        return ctx.malefics if spec == "malefic" else ctx.benefics
    return [spec]


def holds(ctx: Context, lord: str, cond: dict) -> bool:
    """All keys of a card's `if` / `unless` hold for the lord (see the cards' header)."""
    for k, v in cond.items():
        k = k.removeprefix("also_")
        if k == "lord_nature":
            ok = lord in _group(ctx, v)
        elif k == "related_to":
            ok = any(q != lord and (ctx.signs[q] == ctx.signs[lord] or ctx.aspects(q, lord))
                     for q in _group(ctx, v))
        elif k == "joined_with":
            ok = any(q != lord and ctx.signs[q] == ctx.signs[lord] for q in _group(ctx, v))
        elif k == "aspected_by":
            ok = any(q != lord and ctx.aspects(q, lord) for q in _group(ctx, v))
        elif k == "house_has":
            ok = any(q != lord and ctx.signs[q] == ctx.signs[lord] for q in _group(ctx, v))
        elif k == "lord_dignity":
            ok = ctx.dignity(lord) in v
        elif k == "lord_strong":
            ok = (strength(ctx, lord) == "full") == bool(v)
        elif k == "lord_weak":
            ok = (ctx.dignity(lord) == "debilitated") == bool(v)
        else:
            raise ValueError(f"unknown condition {k!r}")
        if not ok:
            return False
    return True


def _evidence(ctx: Context, lord: str, h: int, n: int) -> list[str]:
    from .i18n import ordinal
    out = [f"{lord} rules the {ordinal(h)} house and is in the {ordinal(n)}",
           f"{lord} is a natural {'benefic' if lord in ctx.benefics else 'malefic'}; dignity: {ctx.dignity(lord)}"]
    joined = [q for q in ctx.signs if q != lord and ctx.signs[q] == ctx.signs[lord]]
    aspecting = [q for q in ctx.signs if q != lord and ctx.aspects(q, lord)]
    if joined:
        out.append(f"with {lord}: {', '.join(joined)}")
    if aspecting:
        out.append(f"aspecting {lord}: {', '.join(aspecting)}")
    return [str(x) for x in out]


def match(chart_or_ctx: Chart | Context, name: str = "bphs_24_bhavesha") -> list[Match]:
    """The cards of one rule file that hold for the chart, with weights and cancellations."""
    ctx = chart_or_ctx if isinstance(chart_or_ctx, Context) else Context.from_chart(chart_or_ctx)
    data = load(name)
    editions = data["source"]["editions"]
    out: list[Match] = []
    for c in data["cards"]:
        h, n = c["when"]["lord_of"], c["when"]["in_house"]
        lord = ctx.lord(h)
        if ctx.house(lord) != n:
            continue
        if "unless" in c and holds(ctx, lord, c["unless"]):
            continue
        st = strength(ctx, lord)
        m = Match(c["id"], _refs(c["id"], editions), lord, h, n, st, _evidence(ctx, lord, h, n),
                  notes=c.get("notes", ""))
        for r in c["results"]:
            if "if" in r and not holds(ctx, lord, r["if"]):
                continue
            if "unless" in r and holds(ctx, lord, r["unless"]):
                continue
            m.results.append(Result(r["say"], list(r["topics"]), r["reads"], r["handling"],
                                    STRENGTH_WEIGHT[st]))
        out.append(m)
    _cancel_dual_lordships(out)
    return out


def _cancel_dual_lordships(matches: list[Match]) -> None:
    """Verse 146: a planet ruling two houses; opposite readings on a topic cancel."""
    by_lord: dict[str, list[Match]] = {}
    for m in matches:
        by_lord.setdefault(m.lord, []).append(m)
    for ms in by_lord.values():
        if len(ms) != 2:
            continue
        a, b = ms
        for ra in a.results:
            for rb in b.results:
                if {ra.reads, rb.reads} == {"favours", "against"} and set(ra.topics) & set(rb.topics) \
                        and ra.handling == rb.handling == "show":
                    ra.cancelled_by = ra.cancelled_by or b.card
                    rb.cancelled_by = rb.cancelled_by or a.card


def for_reading(matches: list[Match]) -> list[dict]:
    """Results a reading for the native may use: shown, not cancelled, with their card.

    Topics marked technical_only in rules/readings/topics.yaml (health) get no written
    text, as in the rule-based readings: a result touching one is left out (its wording
    is about that topic even when it names another).
    """
    from .readings import topics
    technical = {t.id for t in topics().values() if t.technical_only}
    out = []
    for m in matches:
        for r in m.results:
            if r.handling == "show" and r.cancelled_by is None and not technical & set(r.topics):
                u = {"card": m.card, "refs": m.refs, "say": r.say, "topics": r.topics,
                     "reads": r.reads, "weight": r.weight, "title": card_title(m)}
                if isinstance(m, Match):
                    u |= {"lord": m.lord, "lord_of": m.lord_of, "in_house": m.in_house}
                if getattr(m, "period", None):
                    u["period"] = m.period
                out.append(u)
    return out


# ------------------------------------------------------------- general cards (all chapters)
#
# A rule file with `format: general` holds cards whose condition is written in the yoga
# condition language (yogas.evaluate: in_house, occupants, dignity, aspected, joined,
# related, yoga, all / any / not, ...):
#
#   - id: bphs.13.5            book.chapter.verse, a letter for a second card of a verse
#     verses: "5"              as printed in the first edition of source.editions
#     title: Lord of the 2nd in a kendra with a benefic     our wording of the condition
#     when: {...}              the condition
#     unless: {...}            optional: the card does not hold when this holds
#     strength_of: lord:2      optional: results weighed by this planet's strength
#                              (full / half / a quarter, as BPHS 24.145-148); else full
#     results: [{say, topics, reads, handling, if, unless}]   as the bhavesha cards
#
# The file's `kind` says what it is matched against: chart (the birth chart; default),
# transit or period (other modules).

@dataclass
class CardMatch:
    card: str
    refs: dict[str, str]
    title: str
    book: str                  # "BPHS 13" (chapter as in the first edition)
    strength: str | None
    evidence: list[str]
    results: list[Result] = field(default_factory=list)
    notes: str = ""
    period: dict | None = None  # period cards: {"md", "ad", "md_from", "md_to", "ad_from", "ad_to"} (ISO dates)

    def to_dict(self) -> dict:
        return asdict(self)


def rule_files(kind: str = "chart") -> list[str]:
    """Names of the general card files of one kind, in file order."""
    out = []
    for f in sorted(RULES.glob("*.yaml")):
        head = yaml.safe_load(f.read_text(encoding="utf-8").split("\ncards:", 1)[0]) or {}
        if head.get("format") == "general" and head.get("kind", "chart") == kind:
            out.append(f.stem)
    return out


def _general_refs(verses: str, editions: dict) -> dict[str, str]:
    """verses "13.5" (chapter.verse in the first edition); editions map each edition to the
    offset of its chapter numbers from the first (BPHS: Jha = Santhanam + 1 here)."""
    ch, v = verses.split(".", 1)
    return {ed: f"{int(ch) + off}.{v}" for ed, off in editions.items()}


def match_general(ctx: Context, name: str) -> list[CardMatch]:
    from .yogas import _resolve, evaluate
    data = load(name)
    editions = data["source"]["editions"]
    short = data["source"].get("short", data["source"]["text"])
    out = []
    for c in data["cards"]:
        ok, ev = evaluate(c["when"], ctx)
        if not ok or ("unless" in c and evaluate(c["unless"], ctx)[0]):
            continue
        st = strength(ctx, _resolve(ctx, c["strength_of"])) if "strength_of" in c else None
        w = STRENGTH_WEIGHT[st] if st else 1.0
        m = CardMatch(c["id"], {k: v for k, v in (_general_refs(str(c["verses"]), editions) | c.get("refs", {})).items() if v},
                      c["title"],
                      f"{short} {str(c['verses']).split('.')[0]}", st,
                      [str(x) for x in ev], notes=c.get("notes", ""))
        for r in c["results"]:
            if "if" in r and not evaluate(r["if"], ctx)[0]:
                continue
            if "unless" in r and evaluate(r["unless"], ctx)[0]:
                continue
            m.results.append(Result(r["say"], list(r["topics"]), r["reads"], r["handling"], w))
        if m.results:
            out.append(m)
    return out


def match_all(chart_or_ctx: Chart | Context) -> list:
    """Every chart card of every book that holds: the bhavesha chapter (Match) and the
    general files (CardMatch), in that order."""
    ctx = chart_or_ctx if isinstance(chart_or_ctx, Context) else Context.from_chart(chart_or_ctx)
    out: list = list(match(ctx))
    for name in rule_files("chart"):
        out += match_general(ctx, name)
    return out


def running_periods(chart: Chart, jd: float, cfg=None) -> dict | None:
    """The Vimshottari Mahadasha and Antardasha running at jd (UT), with their spans;
    None outside the 120 years laid out from birth."""
    from .config import DEFAULT_CONFIG
    from .dasha import running, vimshottari
    from .timeutil import jd_to_datetime
    cfg = cfg or DEFAULT_CONFIG
    chain = running(vimshottari(chart.grahas["Mo"].longitude, chart.jd_ut, cfg, levels=2), jd)
    iso = lambda x: jd_to_datetime(x).date().isoformat()
    if len(chain) < 2:
        return None
    md, ad = chain[0], chain[1]
    return {"md": md.lord, "ad": ad.lord, "md_from": iso(md.start_jd), "md_to": iso(md.end_jd),
            "ad_from": iso(ad.start_jd), "ad_to": iso(ad.end_jd)}


def match_period(chart: Chart, jd: float, cfg=None) -> list[CardMatch]:
    """Period cards (files of kind "period") that hold for the dasa lords running at jd;
    each match carries the running periods."""
    from dataclasses import replace
    per = running_periods(chart, jd, cfg)
    if per is None:
        return []
    ctx = replace(Context.from_chart(chart), period={"MD": per["md"], "AD": per["ad"]})
    out: list[CardMatch] = []
    for name in rule_files("period"):
        for m in match_general(ctx, name):
            m.period = per
            out.append(m)
    return out


def card_title(m) -> str:
    if isinstance(m, CardMatch):
        return m.title
    from .i18n import ordinal
    return f"Lord of the {ordinal(m.lord_of)} ({m.lord}) in the {ordinal(m.in_house)}"


# ------------------------------------------------------------- private corpus (optional)

def corpus_dir() -> Path:
    """The private corpus folder (docs/corpus.md): JYOTISHNET_CORPUS or ~/jyotish-corpus."""
    import os
    return Path(os.environ.get("JYOTISHNET_CORPUS", Path.home() / "jyotish-corpus")).expanduser()


@lru_cache(maxsize=4)
def _verses(path: str) -> dict[str, dict]:
    import json
    p = Path(path)
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = {"translation": r.get("text", ""), "notes": r.get("notes", ""),
                            "sanskrit": r.get("sanskrit", ""), "label": r.get("label", "")}
    return out


def verse_text(refs: dict[str, str]) -> dict | None:
    """The verse as the editions in the private corpus give it (Santhanam's English and
    notes, Jha's Sanskrit), for the astrologer's own study; None when the corpus is not
    on this computer. Never packaged or committed: the corpus stays outside the repo."""
    vs = _verses(str(corpus_dir() / "bphs" / "bphs.jsonl"))
    s = refs.get("santhanam")
    if not vs or not s:
        return None
    ch, v = s.split(".", 1)
    if f"santhanam:{s}" in vs:
        return vs[f"santhanam:{s}"]
    first = int(v.split("-")[0])
    # a verse inside a range record ("24.145" in "24.145-148")
    for k, r in vs.items():
        if k.startswith(f"santhanam:{ch}.") and "-" in r["label"]:
            a, b = r["label"].replace("½", "").split("-")[:2]
            if a.isdigit() and b.isdigit() and int(a) <= first <= int(b):
                return r
    return None


def kapoor_verse(ref: str) -> dict | None:
    """Phaladeepika in Kapoor's translation from the private corpus ("26.22-23": the
    record holding verse 22 of chapter 26); None when the corpus is not here."""
    vs = _verses(str(corpus_dir() / "phaladeepika" / "kapoor.jsonl"))
    if not vs:
        return None
    ch, v = ref.split(".", 1)
    first = int(v.split("-")[0])
    for k, r in vs.items():
        if k.startswith(f"kapoor:{ch}."):
            a, _, b = r["label"].partition("-")
            if int(a) <= first <= int(b or a):
                return r
    return None
