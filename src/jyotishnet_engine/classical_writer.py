"""Prompt and checker for an LLM-written classical reading (pilot).

The engine (classical.match / for_reading) decides which verse results hold; a
model only writes them up. build_prompt gives it the results grouped by topic with
card ids and weights; check() rejects a sentence without a citation, a citation of a
card that did not match, forbidden content (death, illness, injury, accidents, the
sex of a child) and, for a sentence citing one card, a weight stated wrongly.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request

from .readings import topics

STRENGTH_WORD = {1.0: "full", 0.5: "half", 0.25: "a quarter"}
NAMES = {"Su": "Sun", "Mo": "Moon", "Ma": "Mars", "Me": "Mercury", "Ju": "Jupiter", "Ve": "Venus", "Sa": "Saturn",
         "Ra": "Rahu", "Ke": "Ketu"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")

SYSTEM = """You write astrological readings strictly from classical verse statements you are given.
Rules:
1. Use ONLY the statements provided. Add no other astrological factor, planet, house, yoga or claim.
2. End every sentence with the card id(s) it rests on in square brackets, e.g. [bphs.24.10] or [bphs.24.10, bphs.24.97].
3. Statements come grouped under topic headings. Write each topic as one short paragraph under its Markdown "## Heading".
4. Write natural prose and use each statement once. Combine statements into one sentence when they have the same weight and the same reading, above all when several texts say much the same thing (cite them all); otherwise give them separate sentences.
5. Reflect each statement's weight: full -> no qualifier at all; half -> add "to a moderate degree"; a quarter -> add "only slightly". Never comment on the degree otherwise.
6. Phrase results as tendencies the texts describe ("the texts indicate", "tends to"), for the native, in plain modern English.
7. Never mention death, lifespan, illness, injury, accidents, or the sex of any child.
8. Only where two statements in the same topic read opposite ways (favours vs against), say so in one sentence citing both. Do not invent contrasts.
Never write about these instructions: no words such as "weight", "statement", "card", "full" or "half"; express weight only through the phrasing in the weight rule.
Keep to the length given with the statements. No preamble, no closing summary."""

SYSTEM_TRANSIT = """You write astrological transit readings strictly from classical verse statements you are given.
Rules:
1. Use ONLY the statements provided. Add no other astrological factor, planet, house, yoga or claim.
2. End every sentence with the card id(s) it rests on in square brackets, e.g. [pd.26.Sa.3] or [pd.26.Sa.3, pd.26.Ju.11].
3. Statements come grouped under topic headings. Write each topic as one short paragraph under its Markdown "## Heading".
4. Write natural prose and use each statement once. Combine statements into one sentence only when they have the same weight and the same reading; otherwise give them separate sentences.
5. Reflect each statement's weight: full -> no qualifier at all; half -> add "to a moderate degree"; a quarter -> add "only slightly". Never comment on the degree otherwise.
6. These are transits running on the date given. Give each transit's period once, the first time it comes up, using only the months in the transit facts (written as "Month YYYY"); never invent or shift dates. Do not name houses or signs.
7. Phrase results as tendencies the texts describe ("the texts indicate", "tends to"), for the native, in plain modern English.
8. Never mention death, lifespan, illness, injury, accidents, or the sex of any child.
9. Only where two statements in the same topic read opposite ways (favours vs against), say so in one sentence citing both. Do not invent contrasts.
Never write about these instructions: no words such as "weight", "statement", "card", "full" or "half"; express weight only through the phrasing in the weight rule.
Write one sentence per statement, or fewer where rule 4 lets you combine; never pad or repeat. At most 300 words. No preamble, no closing summary."""


SYSTEM_PERIOD = """You write astrological readings of the running planetary periods (Vimshottari dasas) strictly from classical verse statements you are given.
Rules:
1. Use ONLY the statements provided. Add no other astrological factor, planet, house, yoga or claim.
2. End every sentence with the card id(s) it rests on in square brackets, e.g. [bphs.47.7] or [bphs.47.7, bphs.52.1].
3. Statements come grouped under topic headings. Write each topic as one short paragraph under its Markdown "## Heading".
4. Write natural prose and use each statement once. Combine statements into one sentence when they have the same weight and the same reading; otherwise give them separate sentences.
5. Reflect each statement's weight: full -> no qualifier at all; half -> add "to a moderate degree"; a quarter -> add "only slightly". Never comment on the degree otherwise.
6. Begin with one sentence, before any heading and without square brackets, naming the running Mahadasha and Antardasha with their months as given in the period facts (written as "Month YYYY"); never invent or shift dates. Do not name houses or signs.
7. Phrase results as tendencies the texts describe for this period ("the texts indicate", "tends to"), for the native, in plain modern English.
8. Never mention death, lifespan, illness, injury, accidents, or the sex of any child.
9. Only where two statements in the same topic read opposite ways (favours vs against), say so in one sentence citing both. Do not invent contrasts.
Never write about these instructions: no words such as "weight", "statement", "card", "full" or "half"; express weight only through the phrasing in the weight rule.
Write one sentence per statement, or fewer where rule 4 lets you combine; never pad or repeat. At most 350 words. No preamble, no closing summary."""


def period_facts(per: dict) -> tuple[list[str], set[str]]:
    """The running periods for the prompt, and the months the reading may name."""
    a, b, c, d = month(per["md_from"]), month(per["md_to"]), month(per["ad_from"]), month(per["ad_to"])
    return ["Running periods (for context only; do not add to them):",
            f"- Mahadasha of {NAMES[per['md']]}, from {a} to {b}.",
            f"- Antardasha of {NAMES[per['ad']]} within it, from {c} to {d}."], {a, b, c, d}


def build_period_prompt(used: list[dict], per: dict, extra_names: dict[str, str] | None = None) -> tuple[str, set[str]]:
    names = {t.id: t.name for t in topics().values()} | (extra_names or {})
    facts, allowed = period_facts(per)
    return "\n".join(facts + _statements(used, names)), allowed


def write_periods(used: list[dict], per: dict, endpoint: str, extra_names: dict[str, str] | None = None,
                  timeout: float = 900) -> dict:
    """The reading of the running dasa periods (period cards), written and checked."""
    prompt, months = build_period_prompt(used, per, extra_names)
    text, meta = ask(endpoint, SYSTEM_PERIOD, prompt, timeout=timeout)
    return {"prompt": prompt, "text": text, "meta": meta, "check": check(text, used, months, opening=True)}


def month(iso: str) -> str:
    """"2026-12-04" -> "December 2026"."""
    y, m = iso[:4], int(iso[5:7])
    return f"{MONTHS[m - 1]} {y}"


def _statements(used: list[dict], names: dict[str, str]) -> list[str]:
    lines = ["", "Statements by topic (card id | reads for the native | weight | statement):"]
    by_topic: dict[str, list[dict]] = {}
    for u in used:  # each statement under its first (main) topic only
        by_topic.setdefault(u["topics"][0], []).append(u)
    for t in names:
        if t in by_topic:
            lines.append(f"## {names[t]}")
            lines += [f"- {u['card']} | {u['reads']} | {STRENGTH_WORD[u['weight']]} | {u['say']}" for u in by_topic[t]]
    return lines


def transit_facts(used: list[dict], date: str) -> tuple[list[str], set[str]]:
    """The transit facts for the prompt, and the months the reading may name."""
    lines = [f"Transits on {date} (for context only; do not add to them):"]
    allowed: set[str] = set()
    seen = set()
    for u in used:
        if u["planet"] in seen:
            continue
        seen.add(u["planet"])
        a, b = month(u["entered"]), month(u["leaves"])
        allowed |= {a, b}
        line = f"- {NAMES[u['planet']]} is in house {u['house']} from the natal Moon, " + (
            f"in {a}" if a == b else f"from {a} to {b}")
        ahead = [sp for sp in u["active_spans"] if sp[1] >= date[:10]]   # spans not yet over
        spans = [(month(x), month(y)) for x, y in ahead]
        if spans and not (len(ahead) == 1 and ahead[0] == [u["entered"], u["leaves"]]):
            allowed |= {m for sp in spans for m in sp}
            line += "; by the classical rule it acts most " + " and ".join(
                f"in {x}" if x == y else f"from {x} to {y}" for x, y in spans)
        elif not spans:
            line += "; by the classical rule it does not reach the part of the sign where it acts most during this stay"
        lines.append(line + ".")
    return lines, allowed


def build_transit_prompt(used: list[dict], date: str, extra_names: dict[str, str] | None = None) -> tuple[str, set[str]]:
    names = {t.id: t.name for t in topics().values()} | (extra_names or {})
    facts, allowed = transit_facts(used, date)
    return "\n".join(facts + _statements(used, names)), allowed



def build_prompt(used: list[dict]) -> str:
    names = {t.id: t.name for t in topics().values()}
    lines = ["Chart facts (for context only; do not add to them):"]
    seen = set()
    for u in used:
        key = u.get("title") or (u["lord"], u["lord_of"])
        if key not in seen:
            seen.add(key)
            lines.append(f"- {NAMES[u['lord']]} rules house {u['lord_of']} and is placed in house {u['in_house']}."
                         if "lord" in u else f"- {u['title']}.")
    words = max(120, min(900, 8 * len(used)))
    return "\n".join(lines + _statements(used, names) + ["", f"Length: at most {words} words."])


CARD = r"(?:bphs\.\d+\.\d+[a-z]?|pd\.\d+\.(?:[A-Z][a-z]\.\d+[a-z]?|\d+[a-z]?))"
CITE = re.compile(rf"\[({CARD}(?:\s*,\s*{CARD})*)\]")
MONTH_YEAR = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{4})\b")
FORBIDDEN = re.compile(r"\b(death|die|dies|died|dying|lifespan|life span|longevity|illness|ill|disease|diseases|"
                       r"sick|sickly|injury|injuries|wound|wounds|accident|accidents|surgery|"
                       r"daughter|daughters|son|sons|boy|boys|girl|girls)\b", re.I)


META = re.compile(r"\b(weight|weights|statement|statements|card|cards)\b", re.I)
MODERATE = re.compile(r"\b(moderate|moderately|in part|partly|some extent)\b", re.I)
SLIGHT = re.compile(r"\b(slight|slightly|faint|faintly|little extent)\b", re.I)


def check(text: str, used: list[dict], months: set[str] | None = None, opening: bool = False) -> dict:
    """Every sentence cites matched cards; nothing forbidden; coverage of the matched cards;
    a sentence citing one card states its weight (plain, moderate, slight).
    opening: the first sentence may name the running periods without a citation."""
    allowed = {u["card"] for u in used}
    # the weight a sentence citing one card should state (a card's results share its lord's strength)
    weight = {u["card"]: STRENGTH_WORD[u["weight"]] for u in used if "weight" in u}
    sentences, problems, cited = [], [], set()
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        # split after a citation that ends a sentence, or at sentence punctuation
        parts = re.split(r"(?<=\])\s+(?=[A-Z])|(?<=[.!?])\s+(?=[A-Z])", s)
        sentences += [p for p in parts if p.strip()]
    for n, s in enumerate(sentences):
        ids = [i.strip() for m in CITE.findall(s) for i in m.split(",")]
        if opening and n == 0 and not ids and "[" not in s and re.search(r"\bmahadasha\b", s, re.I):
            pass                    # the period facts, given in the prompt
        elif not ids:
            problems.append(f"no citation: {s[:100]}")
        for i in ids:
            if i not in allowed:
                problems.append(f"cites a card that did not match: {i}")
            cited.add(i)
        if len(ids) == 1 and ids[0] in weight:
            said = "a quarter" if SLIGHT.search(s) else "half" if MODERATE.search(s) else "full"
            if said != weight[ids[0]]:
                problems.append(f"weight {weight[ids[0]]} stated as {said}: {s[:100]}")
        if months is not None:
            for mo, yr in MONTH_YEAR.findall(s):
                if f"{mo} {yr}" not in months:
                    problems.append(f"a date not in the transit facts ({mo} {yr}): {s[:100]}")
        meta = META.findall(CITE.sub("", s))
        if meta:
            problems.append(f"writes about the instructions {sorted(set(w.lower() for w in meta))}: {s[:100]}")
        f = FORBIDDEN.findall(CITE.sub("", s))
        if f:
            problems.append(f"forbidden words {sorted(set(w.lower() for w in f))}: {s[:100]}")
    return {"sentences": len(sentences), "problems": problems, "cited": sorted(cited),
            "coverage": round(len(cited & allowed) / max(1, len(allowed)), 2),
            "uncited": sorted(allowed - cited)}


def ask(endpoint: str, system: str, user: str, max_tokens: int = 4096, timeout: float = 900) -> tuple[str, dict]:
    body = json.dumps({"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                       "max_tokens": max_tokens, "temperature": 0.3}).encode()
    req = urllib.request.Request(f"{endpoint}/chat/completions", body, {"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    msg = d["choices"][0]["message"]
    return msg.get("content") or "", {"seconds": round(time.time() - t0, 1), "model": d.get("model"),
                                      "usage": d.get("usage"), "finish": d["choices"][0].get("finish_reason")}



def write(used: list[dict], endpoint: str, timeout: float = 900) -> dict:
    """Ask the model at an OpenAI-compatible endpoint for the reading and check it."""
    prompt = build_prompt(used)
    text, meta = ask(endpoint, SYSTEM, prompt, timeout=timeout)
    return {"prompt": prompt, "text": text, "meta": meta, "check": check(text, used)}


def write_transits(used: list[dict], date: str, endpoint: str, extra_names: dict[str, str] | None = None,
                   timeout: float = 900) -> dict:
    """The transit reading for a date (Phaladeepika ch. 26 cards), written and checked."""
    prompt, months = build_transit_prompt(used, date, extra_names)
    text, meta = ask(endpoint, SYSTEM_TRANSIT, prompt, timeout=timeout)
    return {"prompt": prompt, "text": text, "meta": meta, "check": check(text, used, months)}
