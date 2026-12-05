"""Prompt and checker for an LLM-written classical reading (pilot).

The engine (classical.match / for_reading) decides which verse results hold; a
model only writes them up. build_prompt gives it the results grouped by topic with
card ids and weights; check() rejects a sentence without a citation, a citation of a
card that did not match, forbidden content (death, illness, injury, accidents, the
sex of a child) and, for a sentence citing one card, a weight stated wrongly.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .readings import topics

# The model: any server that speaks the OpenAI chat-completions API (a local Qwen through
# the GB10 tunnel by default; OpenAI, Anthropic, OpenRouter, Ollama, vLLM ...). Set in the
# environment of the API process or saved by the desktop app (llm_store); the key is never
# logged, written in plain text or sent to the browser.
DEFAULT_LLM_URL = "http://localhost:18889/v1"


ENV = {"url": "JYOTISHNET_LLM_URL", "model": "JYOTISHNET_LLM_MODEL", "key": "JYOTISHNET_LLM_KEY",
       "timeout": "JYOTISHNET_LLM_TIMEOUT"}
DEFAULT_TIMEOUT = 600.0


def llm_settings() -> dict:
    """The model's URL, model name (required by hosted services), key (sent as a bearer
    token) and timeout (seconds): JYOTISHNET_LLM_URL, _MODEL, _KEY, _TIMEOUT when set,
    else the settings saved by the program (llm_store), else the defaults."""
    from . import llm_store
    saved = llm_store.load()
    url = os.environ.get(ENV["url"]) or saved.get("url") or DEFAULT_LLM_URL
    try:
        timeout = float(os.environ.get(ENV["timeout"]) or saved.get("timeout") or DEFAULT_TIMEOUT)
    except ValueError:
        timeout = DEFAULT_TIMEOUT
    return {"url": url.rstrip("/"),
            "model": os.environ.get(ENV["model"]) or saved.get("model") or None,
            "key": os.environ.get(ENV["key"]) or llm_store.saved_key() or None,
            "timeout": timeout}


def llm_public() -> dict:
    """What the interface may show about the model: never the key."""
    st = llm_settings()
    host = urlparse(st["url"]).hostname or ""
    private = host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local") or bool(
        re.match(r"^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)", host))
    return {"endpoint": st["url"], "host": host, "model": st["model"], "local": private}


class LLMRefused(Exception):
    """The model's server answered with an error (a wrong key or model name, a quota ...)."""

    def __init__(self, code: int, detail: str):
        super().__init__(f"HTTP {code}: {detail}")
        self.code, self.detail = code, detail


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
6. Begin with one sentence, before any heading and without square brackets, naming the running periods (Mahadasha, Antardasha and any shorter ones given) with their dates as given in the period facts (months written as "Month YYYY"); never invent or shift dates. Do not name houses or signs.
7. Phrase results as tendencies the texts describe for this period ("the texts indicate", "tends to"), for the native, in plain modern English.
8. Never mention death, lifespan, illness, injury, accidents, or the sex of any child.
9. Only where two statements in the same topic read opposite ways (favours vs against), say so in one sentence citing both. Do not invent contrasts.
Never write about these instructions: no words such as "weight", "statement", "card", "full" or "half"; express weight only through the phrasing in the weight rule.
Write one sentence per statement, or fewer where rule 4 lets you combine; never pad or repeat. At most 350 words. No preamble, no closing summary."""


def period_facts(per: dict) -> tuple[list[str], set[str]]:
    """The running periods for the prompt, and the months the reading may name."""
    lines, allowed = ["Running periods (for context only; do not add to them):"], set()
    for key, name, within in (("md", "Mahadasha", ""), ("ad", "Antardasha", " within it"),
                              ("pd", "Pratyantardasha", " within that"), ("sd", "Sookshma dasha", " within that"),
                              ("prd", "Prana dasha", " within that")):
        if key in per:
            a, b = month(per[f"{key}_from"]), month(per[f"{key}_to"])
            allowed |= {a, b}
            when = f"from {a} to {b}" if key in ("md", "ad", "pd") else f"{per[f'{key}_from'][:10]} to {per[f'{key}_to'][:10]}"
            lines.append(f"- {name} of {NAMES[per[key]]}{within}, {when}.")
    return lines, allowed


def build_period_prompt(used: list[dict], per: dict, extra_names: dict[str, str] | None = None,
                        topic: str | None = None) -> tuple[str, set[str]]:
    names = _names(extra_names)
    facts, allowed = period_facts(per)
    return "\n".join(facts + _statements(used, names, topic)), allowed


def write_periods(used: list[dict], per: dict, endpoint: str, extra_names: dict[str, str] | None = None,
                  timeout: float = 900, topic: str | None = None) -> dict:
    """The reading of the running dasa periods (period cards), written and checked."""
    prompt, months = build_period_prompt(used, per, extra_names, topic)
    text, meta = ask(endpoint, SYSTEM_PERIOD, prompt, timeout=timeout)
    return {"prompt": prompt, "text": text, "meta": meta, "check": check(text, used, months, opening=True)}


def month(iso: str) -> str:
    """"2026-12-04" -> "December 2026"."""
    y, m = iso[:4], int(iso[5:7])
    return f"{MONTHS[m - 1]} {y}"


def _statements(used: list[dict], names: dict[str, str], topic: str | None = None) -> list[str]:
    """The statements under topic headings: all under the one topic asked for, else each
    under its first (main) topic."""
    lines = ["", "Statements by topic (card id | reads for the native | weight | statement):"]
    by_topic: dict[str, list[dict]] = {}
    for u in used:
        by_topic.setdefault(topic or u["topics"][0], []).append(u)
    order = [t for t in names if t in by_topic] + [t for t in by_topic if t not in names]
    for t in order:
        lines.append(f"## {names.get(t, t.replace('_', ' ').capitalize())}")
        lines += [f"- {u['card']} | {u['reads']} | {STRENGTH_WORD[u['weight']]} | {u['say']}" for u in by_topic[t]]
    return lines


def _names(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Topic names: the readings' topics, then those the card files add (wellbeing ...)."""
    from . import classical
    names = {t.id: t.name for t in topics().values()}
    for kind in ("chart", "period"):
        for f in classical.rule_files(kind):
            names = classical.load(f).get("topic_names", {}) | names
    return names | (extra or {})


YOGA_TITLE = re.compile(r"\byogas?\b", re.I)


def _fact(title: str) -> str | None:
    """A card's condition as a chart fact, without the name of a yoga: "Chamara yoga (the
    1st with a benefic ...)" gives its condition; a bare yoga name gives nothing."""
    m = re.match(r"^[^(]*\byoga\b[^(]*\((.*)\)\s*$", title, re.I)
    if m:
        inner = m.group(1).strip()
        return None if YOGA_TITLE.search(inner) else inner[0].upper() + inner[1:]
    return None if YOGA_TITLE.search(title) else title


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
    names = _names(extra_names)
    facts, allowed = transit_facts(used, date)
    return "\n".join(facts + _statements(used, names)), allowed



def build_prompt(used: list[dict], topic: str | None = None) -> str:
    """The user prompt: the chart facts behind the statements (no yoga names), the
    statements by topic (all under `topic` when one is asked for) and the length."""
    names = _names()
    lines = ["Chart facts (for context only; do not add to them):"]
    seen = set()
    for u in used:
        fact = (f"{NAMES[u['lord']]} rules house {u['lord_of']} and is placed in house {u['in_house']}"
                if u.get("lord") else _fact(u.get("title") or ""))
        if fact and fact not in seen:
            seen.add(fact)
            lines.append(f"- {fact.rstrip('.')}.")
    words = max(120, min(900, 8 * len(used)))
    return "\n".join(lines + _statements(used, names, topic) + ["", f"Length: at most {words} words."])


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
        if YOGA_TITLE.search(CITE.sub("", s)):
            problems.append(f"names a yoga (the statements name none): {s[:100]}")
        meta = META.findall(CITE.sub("", s))
        if meta:
            problems.append(f"writes about the instructions {sorted(set(w.lower() for w in meta))}: {s[:100]}")
        f = FORBIDDEN.findall(CITE.sub("", s))
        if f:
            problems.append(f"forbidden words {sorted(set(w.lower() for w in f))}: {s[:100]}")
    return {"sentences": len(sentences), "problems": problems, "cited": sorted(cited),
            "coverage": round(len(cited & allowed) / max(1, len(allowed)), 2),
            "uncited": sorted(allowed - cited)}


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise LLMRefused(e.code, e.read().decode("utf-8", "replace")[:400]) from None


def llm_check(timeout: float = 15) -> dict:
    """Is the configured server there? GET {url}/models with the key: ok, the model ids it
    lists (at most 200), and whether the chosen model is among them (None when the server
    lists none). Never returns the key."""
    st = llm_settings()
    headers = {"Authorization": f"Bearer {st['key']}"} if st["key"] else {}
    out = {"ok": False, "endpoint": st["url"], "model": st["model"], "models": [], "has_model": None, "error": None}
    req = urllib.request.Request(f"{st['url']}/models", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            out["error"] = f"HTTP {e.code}: the server refused the key"
        elif e.code == 404:            # reachable, but it has no model list
            out["ok"] = True
        else:
            out["error"] = f"HTTP {e.code}"
        return out
    except (OSError, ValueError) as e:
        out["error"] = f"not reachable ({getattr(e, 'reason', e)})"
        return out
    items = d.get("data") or d.get("models") or [] if isinstance(d, dict) else []
    ids = [str(m.get("id") or m.get("name") or m.get("model")) for m in items if isinstance(m, dict)]
    out.update(ok=True, models=ids[:200])
    if ids and st["model"]:
        out["has_model"] = st["model"] in ids
    return out


def ask(endpoint: str, system: str, user: str, max_tokens: int = 4096, timeout: float = 900) -> tuple[str, dict]:
    """One chat completion. JYOTISHNET_LLM_MODEL and JYOTISHNET_LLM_KEY are added when set.
    A server that refuses max_tokens or temperature (OpenAI's reasoning models) is asked
    again with max_completion_tokens and its own temperature."""
    st = llm_settings()
    body: dict = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                  "max_tokens": max_tokens, "temperature": 0.3}
    if st["model"]:
        body["model"] = st["model"]
    headers = {"Content-Type": "application/json"}
    if st["key"]:
        headers["Authorization"] = f"Bearer {st['key']}"
    url = f"{endpoint.rstrip('/')}/chat/completions"
    t0 = time.time()
    try:
        d = _post(url, body, headers, timeout)
    except LLMRefused as e:
        if e.code != 400 or not re.search(r"max_tokens|max_completion_tokens|temperature", e.detail):
            raise
        body.pop("temperature")
        body["max_completion_tokens"] = 4 * body.pop("max_tokens")   # reasoning tokens count too
        d = _post(url, body, headers, timeout)
    msg = d["choices"][0]["message"]
    return msg.get("content") or "", {"seconds": round(time.time() - t0, 1), "model": d.get("model"),
                                      "usage": d.get("usage"), "finish": d["choices"][0].get("finish_reason")}


def write(used: list[dict], endpoint: str, timeout: float = 900, topic: str | None = None) -> dict:
    """Ask the model at an OpenAI-compatible endpoint for the reading and check it."""
    prompt = build_prompt(used, topic)
    text, meta = ask(endpoint, SYSTEM, prompt, timeout=timeout)
    return {"prompt": prompt, "text": text, "meta": meta, "check": check(text, used)}


def write_transits(used: list[dict], date: str, endpoint: str, extra_names: dict[str, str] | None = None,
                   timeout: float = 900) -> dict:
    """The transit reading for a date (Phaladeepika ch. 26 cards), written and checked."""
    prompt, months = build_transit_prompt(used, date, extra_names)
    text, meta = ask(endpoint, SYSTEM_TRANSIT, prompt, timeout=timeout)
    return {"prompt": prompt, "text": text, "meta": meta, "check": check(text, used, months)}
