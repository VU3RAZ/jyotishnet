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
NAMES = {"Su": "Sun", "Mo": "Moon", "Ma": "Mars", "Me": "Mercury", "Ju": "Jupiter", "Ve": "Venus", "Sa": "Saturn"}

SYSTEM = """You write astrological readings strictly from classical verse statements you are given.
Rules:
1. Use ONLY the statements provided. Add no other astrological factor, planet, house, yoga or claim.
2. End every sentence with the card id(s) it rests on in square brackets, e.g. [bphs.24.10] or [bphs.24.10, bphs.24.97].
3. Statements come grouped under topic headings. Write each topic as one short paragraph under its Markdown "## Heading".
4. Write natural prose and use each statement once. Combine statements into one sentence only when they have the same weight and the same reading; otherwise give them separate sentences.
5. Reflect each statement's weight: full -> state it plainly; half -> "to a moderate degree"; a quarter -> "only slightly".
6. Phrase results as tendencies the texts describe ("the texts indicate", "tends to"), for the native, in plain modern English.
7. Never mention death, lifespan, illness, injury, accidents, or the sex of any child.
8. Only where two statements in the same topic read opposite ways (favours vs against), say so in one sentence citing both. Do not invent contrasts.
Write 120-300 words. No preamble, no closing summary."""


def build_prompt(used: list[dict]) -> str:
    names = {t.id: t.name for t in topics().values()}
    lines = ["Chart facts (for context only; do not add to them):"]
    seen = set()
    for u in used:
        key = (u["lord"], u["lord_of"])
        if key not in seen:
            seen.add(key)
            lines.append(f"- {NAMES[u['lord']]} rules house {u['lord_of']} and is placed in house {u['in_house']}.")
    lines += ["", "Statements by topic (card id | reads for the native | weight | statement):"]
    by_topic: dict[str, list[dict]] = {}
    for u in used:  # each statement under its first (main) topic only
        by_topic.setdefault(u["topics"][0], []).append(u)
    for t in names:
        if t in by_topic:
            lines.append(f"## {names[t]}")
            lines += [f"- {u['card']} | {u['reads']} | {STRENGTH_WORD[u['weight']]} | {u['say']}" for u in by_topic[t]]
    return "\n".join(lines)


CITE = re.compile(r"\[(bphs\.\d+\.\d+(?:\s*,\s*bphs\.\d+\.\d+)*)\]")
FORBIDDEN = re.compile(r"\b(death|die|dies|died|dying|lifespan|life span|longevity|illness|ill|disease|diseases|"
                       r"sick|sickly|injury|injuries|wound|wounds|accident|accidents|surgery|"
                       r"daughter|daughters|son|sons|boy|boys|girl|girls)\b", re.I)


MODERATE = re.compile(r"\b(moderate|moderately|in part|partly|some extent)\b", re.I)
SLIGHT = re.compile(r"\b(slight|slightly|faint|faintly|little extent)\b", re.I)


def check(text: str, used: list[dict]) -> dict:
    """Every sentence cites matched cards; nothing forbidden; coverage of the matched cards;
    a sentence citing one card states its weight (plain, moderate, slight)."""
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
    for s in sentences:
        ids = [i.strip() for m in CITE.findall(s) for i in m.split(",")]
        if not ids:
            problems.append(f"no citation: {s[:100]}")
        for i in ids:
            if i not in allowed:
                problems.append(f"cites a card that did not match: {i}")
            cited.add(i)
        if len(ids) == 1 and ids[0] in weight:
            said = "a quarter" if SLIGHT.search(s) else "half" if MODERATE.search(s) else "full"
            if said != weight[ids[0]]:
                problems.append(f"weight {weight[ids[0]]} stated as {said}: {s[:100]}")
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
