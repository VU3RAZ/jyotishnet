"""Split the Devanagari OCR of a Sanskrit BPHS edition into one record per verse.

Input: the archive.org OCR text (_djvu.txt) of Brihat Parashar Hora Shastra
with the Sudha (Hindi) commentary by Pt. Dev Chandra Jha, Kashi Sanskrit
Series 220, Chaukhamba. The output stays in the private corpus folder (see
docs/corpus.md).

Layout: a chapter opens with "अथ ...अध्यायः ॥ N ॥" and closes with
"इति ... ॥ N ॥"; each verse is one to three lines of Sanskrit ending in
"॥ n ॥"; the Hindi commentary follows, often for a group of verses
("॥ १-५ ॥"). Commentary lines are told from verse lines by common Hindi words.

Usage:
  python tools/corpus/parse_sanskrit_jha.py JHA_djvu.txt --out DIR
writes DIR/jha.jsonl and DIR/jha_report.txt.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

EDITION = "jha-chaukhamba"
DIGITS = str.maketrans("०१२३४५६७८९<", "01234567898")  # OCR reads ८ as "<"
NUM = r"[०-९<\d]{1,3}"
RE_OPEN = re.compile(r"^\W{0,4}\d?\s*अथ\s+(.{2,60}?)\s*[;:]?\s*॥\s*(" + NUM + r")\s*॥")
RE_CLOSE = re.compile(r"(समाप्तः|समाप्त:|ध्यायः|ध्याय:|भ्यायः)\s*॥\s*(" + NUM + r")\s*॥\s*$")
RE_VERSE_END = re.compile(r"(?:॥|।।|\|\|)\s*(" + NUM + r")\s*(?:॥|।।|\|\||॥\s*)\s*\S{0,2}\s*$")
# Hindi words that do not occur in the verses
HINDI = re.compile(r"(^|\s)(है|हैं|हो|होता|होती|होते|तो|और|में|का|की|के|से|को|यदि|वाला|वाली|करता|जाता|हे|एवं)(\s|$|[।,])")
DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def num(s: str) -> int:
    return int(s.translate(DIGITS))


def is_sanskrit_line(ln: str) -> bool:
    deva = len(DEVANAGARI.findall(ln))
    return deva >= 8 and deva / max(1, len(ln.replace(" ", ""))) > 0.6 and not HINDI.search(ln)


def parse(text: str) -> tuple[list[dict], list[str]]:
    lines = text.splitlines()
    verses: list[dict] = []
    problems: list[str] = []
    chapter, title, expected = 0, "", 1
    buf: list[tuple[int, str]] = []  # Sanskrit lines since the last verse end

    for i, raw in enumerate(lines, 1):
        ln = raw.strip()
        m = RE_OPEN.match(ln)
        if m:
            n = num(m.group(2))
            if chapter < n <= chapter + 4:
                if n != chapter + 1:
                    problems.append(f"line {i}: chapter {n} opens after {chapter}")
                chapter, title, expected, buf = n, m.group(1).strip(), 1, []
                continue
        c = RE_CLOSE.search(ln)
        if c and ln.lstrip("'` ").startswith(("इति", "इति")) or (c and "समाप्त" in ln):
            n = num(c.group(2))
            if n == chapter + 1:  # this chapter's opening line was lost in OCR
                problems.append(f"line {i}: chapter {n} closes without an opening")
                chapter, title = n, ""
            buf = []
            if n >= chapter:
                expected = 1  # next chapter's verses start again
            continue
        if not ln:
            continue
        if not is_sanskrit_line(ln):
            buf = []
            continue
        buf.append((i, ln))
        e = RE_VERSE_END.search(ln)
        if e and chapter:
            n = num(e.group(1))
            if expected <= n <= expected + 8 and len(buf) <= 4:
                if n != expected:
                    problems.append(f"ch{chapter}: verses {expected}-{n - 1} missing before line {i}")
                body = " ".join(t for _, t in buf)
                body = RE_VERSE_END.sub("", body).strip() + f" ॥ {n} ॥"
                verses.append({"id": f"jha:{chapter}.{n}", "edition": EDITION, "chapter": chapter,
                               "chapter_title": title, "verse": n, "sanskrit": body,
                               "src_line": buf[0][0]})
                expected = n + 1
            buf = []
        elif len(buf) > 4:
            buf = buf[-4:]
    return verses, problems


def report(verses: list[dict], problems: list[str]) -> str:
    by: dict[int, list[dict]] = {}
    for v in verses:
        by.setdefault(v["chapter"], []).append(v)
    out = [f"{len(verses)} verses, {len(by)} chapters", ""]
    for c in sorted(by):
        vs = by[c]
        out.append(f"ch {c:3d}  verses {len(vs):4d}  last {vs[-1]['verse']:4d}  {vs[0]['chapter_title']}")
    return "\n".join(out + ["", f"{len(problems)} problems:"] + problems) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    verses, problems = parse(a.src.read_text(errors="replace"))
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "jha.jsonl", "w") as f:
        for v in verses:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    rep = report(verses, problems)
    (a.out / "jha_report.txt").write_text(rep)
    print(rep.splitlines()[0], f"; {len(problems)} problems")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
