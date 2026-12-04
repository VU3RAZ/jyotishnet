"""Split G. S. Kapoor's English Phaladeepika (PDF text) into one record per verse.

Input: the text layer of the PDF (pdftotext -layout). The output stays in the private
corpus folder (see docs/corpus.md).

Layout: a chapter opens with a line "Chapter N" alone and closes with "Thus ends the
... chapter"; a verse (or group) starts on an indented line "N." or "N-M." ("9-11.");
the translator's notes start with "Notes" or "Note" and are kept apart; page numbers
are lines of digits alone. Kapoor's printing has slips (chapter 26 prints verse 25 as
"30"); a number that goes backwards is kept as printed and flagged.

Usage:
  python tools/corpus/parse_phaladeepika_kapoor.py kapoor.txt --out DIR
writes DIR/kapoor.jsonl.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

RE_CHAPTER = re.compile(r"^\s*Chapter\s+(\d{1,2})\s*$")
RE_END = re.compile(r"^\s*Thus ends the")
# "N." or "N-M." ; a range may also lack the full stop before a capital ("18-20 The effects")
RE_VERSE = re.compile(r"^\s{2,}(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s*\.\s*(.*)$"
                      r"|^\s{2,}(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([A-Z].*)$")
RE_NOTES = re.compile(r"^\s*Notes?\s*[—–:-]")
RE_PAGE = re.compile(r"^\s*\d{1,3}\s*$")


def parse(lines: list[str]) -> list[dict]:
    out: list[dict] = []
    chapter = None
    cur: dict | None = None
    in_notes = False

    def close():
        nonlocal cur
        if cur:
            cur["text"] = re.sub(r"\s+", " ", cur["text"]).strip()
            cur["notes"] = re.sub(r"\s+", " ", cur["notes"]).strip()
            out.append(cur)
        cur = None

    for i, line in enumerate(lines, 1):
        m = RE_CHAPTER.match(line)
        if m:
            close()
            chapter, in_notes = int(m.group(1)), False
            continue
        if chapter is None or RE_PAGE.match(line):
            continue
        if RE_END.match(line):
            close()
            chapter = None
            continue
        v = RE_VERSE.match(line)
        g = (v.group(1, 2, 3) if v and v.group(1) else v.group(4, 5, 6)) if v else None
        if g and cur and cur["chapter"] == chapter:
            # a lower number is body text (a numbered table row), unless the current
            # label is itself a misprint (higher than the verse after it): 23, 30, 26
            a = int(g[0])
            end = lambda r: int(r["label"].split("-")[-1])
            before = out[-1] if out and out[-1]["chapter"] == chapter else None
            if a <= end(cur) and not (before and a > end(before)):
                g = None
        if g and (not cur or int(g[0]) != int(cur["label"].split("-")[0])):
            a, b = int(g[0]), int(g[1] or g[0])
            prev = cur if cur and cur["chapter"] == chapter else None
            flags = []
            if prev and a <= int(prev["label"].split("-")[-1]):
                flags.append("number_out_of_order")
            close()
            label = f"{a}-{b}" if b != a else str(a)
            cur = {"id": f"kapoor:{chapter}.{label}", "chapter": chapter, "label": label,
                   "text": g[2], "notes": "", "flags": flags, "line": i}
            in_notes = False
            continue
        if cur is None:
            continue
        if RE_NOTES.match(line):
            in_notes = True
        cur["notes" if in_notes else "text"] += " " + line.strip()
    close()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    recs = parse(a.text.read_text(encoding="utf-8", errors="replace").splitlines())
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "kapoor.jsonl", "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    by_ch: dict[int, int] = {}
    for r in recs:
        by_ch[r["chapter"]] = by_ch.get(r["chapter"], 0) + 1
    print(len(recs), "records;", " ".join(f"{c}:{n}" for c, n in sorted(by_ch.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
