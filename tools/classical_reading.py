"""Classical reading (pilot): verse cards matched by the engine, written up by a local LLM.

The engine (jyotishnet_engine.classical) decides which verse cards hold for a chart.
The model only writes: it gets the matched results (our wording of the verses, with
the card ids and the lord's strength) and must cite a card for every sentence. The
checker then rejects sentences without a citation, citations of cards that did not
match, and forbidden content (death, illness, accidents, the sex of a child).

  python tools/classical_reading.py --golden <name> [--endpoint URL] [--out DIR]
  python tools/classical_reading.py --date 1990-05-17T08:30 --lat 18.52 --lon 73.86 --tz Asia/Kolkata

The endpoint is any OpenAI-compatible chat server (llama.cpp's llama-server); the
default is a local tunnel to the GB10 (ssh -L 18889:10.10.10.21:8889 via TERMSERVER).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jyotishnet_engine import classical  # noqa: E402
from jyotishnet_engine.chart import build_chart  # noqa: E402
from jyotishnet_engine.readings import topics  # noqa: E402
from jyotishnet_engine.timeutil import BirthData  # noqa: E402
from jyotishnet_engine.yogas import Context  # noqa: E402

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


def chart_from_args(a) -> tuple[str, object]:
    if a.golden:
        sys.path.insert(0, str(ROOT / "tests" / "golden"))
        from jhora_parser import parse
        path = ROOT / "tests" / "golden" / "jhora" / f"{a.golden}.txt"
        g = parse(path)
        birth = BirthData(g.local, g.latitude, g.longitude, utc_offset_hours=g.utc_offset_hours,
                          altitude_m=g.altitude_m)
        return g.name, build_chart(birth)
    birth = BirthData(datetime.fromisoformat(a.date), a.lat, a.lon, tz_name=a.tz)
    return a.date, build_chart(birth)


def build_prompt(ctx: Context, used: list[dict]) -> str:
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


def ask(endpoint: str, system: str, user: str, max_tokens: int = 4096) -> tuple[str, dict]:
    body = json.dumps({"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                       "max_tokens": max_tokens, "temperature": 0.3}).encode()
    req = urllib.request.Request(f"{endpoint}/chat/completions", body, {"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.load(r)
    msg = d["choices"][0]["message"]
    return msg.get("content") or "", {"seconds": round(time.time() - t0, 1), "model": d.get("model"),
                                      "usage": d.get("usage"), "finish": d["choices"][0].get("finish_reason")}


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--golden")
    ap.add_argument("--date")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--tz", default="Asia/Kolkata")
    ap.add_argument("--endpoint", default="http://localhost:18889/v1")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--prompt-only", action="store_true")
    a = ap.parse_args(argv)

    name, chart = chart_from_args(a)
    ctx = Context.from_chart(chart)
    matches = classical.match(ctx)
    used = classical.for_reading(matches)
    prompt = build_prompt(ctx, used)
    if a.prompt_only:
        print(prompt)
        return 0
    text, meta = ask(a.endpoint, SYSTEM, prompt)
    report = check(text, used)
    result = {"chart": name, "matches": [m.to_dict() for m in matches], "prompt": prompt,
              "reading": text, "meta": meta, "check": report}
    print(text, "\n\n---", json.dumps({**meta, **{k: report[k] for k in ("sentences", "coverage")},
                                         "problems": report["problems"]}, indent=1))
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"\W+", "_", a.golden or name)
        (a.out / f"{stem}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
    return 0 if not report["problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
