"""Split the OCR text of Santhanam's BPHS translation into one record per verse.

The input is the archive.org DjVu OCR text of R. Santhanam, Brihat Parasara
Hora Sastra (Ranjan Publications, 1984), volumes 1 and 2. The translation is
under copyright: the output corpus stays in a private folder outside this
repository (see docs/corpus.md); this script holds no text of the book.

Layout of the OCR text, page by page:
  running heads ("Chapter 24", "Brihat Parasara Hora Sastra") and page numbers;
  each verse as a Sanskrit block (OCR garbage: the Devanagari was not read),
  then the English translation starting "13. ..." or "6-7. ...",
  then optionally the translator's "Notes : ..." (his commentary, not Parasara).
A chapter starts with a "Chapter N" line followed by its title, and its verse
numbers start again at 1.

Usage:
  python tools/corpus/parse_santhanam.py VOL1.txt VOL2.txt --out DIR
writes DIR/santhanam.jsonl and DIR/santhanam_report.txt.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

EDITION = "santhanam-1984"

RE_HEAD_CHAPTER = re.compile(
    r"^\s*(?:Ch[a-z]{3,6}|C\S{2,4}ter)\s*([0-9SlIOo<]{1,2})\s*[.,;\-*]?\s*(?:\d{1,4}'?\s*)?$")
RE_HEAD_BOOK = re.compile(r"^\s*Brihat\s+Para\w*\s+\w+\s+Sastra\s*$", re.I)
RE_PAGE_NO = re.compile(r"^\s*\d{1,4}\s*$")
# "13. text", "6-7. text", "1 -2. text"; OCR sometimes writes "," for "."
# Half verses: Santhanam writes "8-12½"; the OCR reads ½ as "*", "\\" or a
# trailing "1" ("13-141" for 13-14½).
HALF = r"(½|\*|\\|\s?1/2)?"
RE_VERSE = re.compile(r"^\s*(\d{1,3})" + HALF + r"\s*(?:[-–]\s*(\d{1,4})" + HALF + r")?\s*[.,]\s+(\S.*)$", re.S)
RE_NOTES = re.compile(r"^\s*Notes?\s*[:;i!]\s*", re.I)
RE_HEADING = re.compile(r"^([A-Z0-9][A-Z0-9 ,'&()\-]{6,}?(?:\([^)]*\))?)\s*:\s*(.*)$", re.S)
RE_WORD = re.compile(r"[A-Za-z]+")
SENTENCE_END = (".", "?", "!", ")", '"', "'", "”", "’", ":")


@dataclass
class Verse:
    chapter: int
    verse_from: int
    verse_to: int
    text: str
    label: str  # as printed: "13", "6-7", "8-12½"
    vol: int
    src_line: int
    chapter_title: str = ""
    heading: str = ""
    notes: str = ""
    flags: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"santhanam:{self.chapter}.{self.label}"

    def record(self) -> dict:
        d = asdict(self)
        return {"id": self.id, "edition": EDITION, **d}


def load_words(paths=("/usr/share/dict/american-english", "/usr/share/dict/british-english")) -> set[str]:
    words: set[str] = set()
    for p in paths:
        if Path(p).exists():
            words |= {w.strip().lower() for w in Path(p).read_text(errors="ignore").split() if w.isalpha()}
    if not words:
        sys.exit("no English word list found (install wamerican)")
    return words


def english_ratio(text: str, words: set[str]) -> tuple[float, int]:
    toks = [t.lower() for t in RE_WORD.findall(text) if len(t) >= 2]
    if not toks:
        return 0.0, 0
    return sum(t in words for t in toks) / len(toks), len(toks)


def is_english(text: str, words: set[str]) -> bool:
    ratio, n = english_ratio(text, words)
    # Sanskrit OCR garbage scores well under 0.3; translations with Sanskrit
    # terms (Lagna, Navamsa, yoga names) stay above 0.55.
    return n >= 1 and ratio >= 0.55 and not (n <= 2 and ratio < 1.0)


def join_lines(lines: list[str], words: set[str]) -> str:
    out = ""
    for ln in (l.strip() for l in lines):
        if not ln:
            continue
        if out.endswith("-") and ln[:1].islower():
            head = out[:-1]
            m = re.search(r"([A-Za-z]+)$", head)
            first = RE_WORD.match(ln)
            if m and first and (m.group(1) + first.group(0)).lower() in words:
                out = head + ln  # "happi-" + "ness"
            else:
                out = out + ln  # "ill-" + "fame"
        else:
            out = f"{out} {ln}" if out else ln
    return re.sub(r"\s+", " ", out).strip()


@dataclass
class Block:
    line: int  # 1-based line of the first line
    text: str
    english: bool
    chapter_head: int | None = None  # "Chapter N" running head or chapter start
    title_candidate: str = ""


def looks_like_title(line: str) -> bool:
    """A chapter title line: short, starting with a capital, no sentence at the end.

    Titles may be lower case after the first word ("Remedial measures to obtain
    relief") and may end in a comma when they run over two lines.
    """
    t = re.sub(r"^I\s+", "", line.strip().lstrip(".,'\u2018 |")).rstrip()
    if not t or t.endswith((".", ";", ":")) and not t.endswith("etc.") or RE_PAGE_NO.match(t) or RE_VERSE.match(t):
        return False
    if re.search(r"[^A-Za-z0-9 ,.'\u2019()\-&/\u2014]", t):
        return False
    ws = re.findall(r"[A-Za-z]+", t)
    return bool(ws) and len(ws) <= 8 and t[0].isupper() and (len(ws) >= 2 or len(ws[0]) >= 5)


def parse_chapter_no(s: str) -> int | None:
    s = s.replace(" ", "").translate(str.maketrans("SlIOo", "51100", "<"))
    return int(s) if s.isdigit() else None


def blocks_of(text: str, words: set[str]) -> list[Block]:
    """Blank-line separated blocks, with running heads and page numbers removed.

    A "Chapter N" line followed by a short title line becomes a block with
    chapter_head set and title_candidate filled; a bare running head gives a
    block with chapter_head set and no title.
    """
    lines = text.splitlines()
    blocks: list[Block] = []
    cur: list[str] = []
    cur_start = 0

    def flush():
        nonlocal cur
        if cur:
            joined = join_lines(cur, words)
            if joined:
                blocks.append(Block(cur_start, joined, is_english(joined, words)))
        cur = []

    i = 0
    while i < len(lines):
        ln = lines[i]
        m = RE_HEAD_CHAPTER.match(ln)
        if m:
            flush()
            # look at the next non-blank line for a title
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            nxt = lines[j].strip() if j < len(lines) else ""
            if len(nxt) <= 3 and j + 1 < len(lines):  # "f '" OCR debris
                j += 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                nxt = lines[j].strip() if j < len(lines) else ""
            title = ""
            if looks_like_title(nxt):
                # a title may run over two lines ("Effects of the Antardasas" / "of Rahu")
                title = nxt.strip().lstrip(".,' ")
                k = j + 1
                if k < len(lines) and lines[k].strip() and len(lines[k].split()) <= 6 \
                        and looks_like_title(lines[k]):
                    title += " " + lines[k].strip()
                    j = k
                i = j
            blocks.append(Block(i + 1, "", False, parse_chapter_no(m.group(1)) or -1, title))
            i += 1
            continue
        if RE_HEAD_BOOK.match(ln) or RE_PAGE_NO.match(ln) or not ln.strip():
            flush()
            i += 1
            continue
        if not cur:
            cur_start = i + 1
        cur.append(ln)
        i += 1
    flush()
    return blocks


def split_heading(text: str) -> tuple[str, str]:
    m = RE_HEADING.match(text)
    if m:
        head = m.group(1)
        letters = [c for c in re.sub(r"\([^)]*\)", "", head) if c.isalpha()]
        if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8:
            return head.strip(" :"), m.group(2).strip()
    return "", text


def similar(a: str, b: str) -> float:
    norm = lambda x: re.sub(r"[^a-z]", "", x.lower())
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def chapter_starts(blocks: list[Block], first_chapter: int, titles: dict[int, str],
                   problems: list[str], vol: int) -> dict[int, tuple[int, str]]:
    """Block index -> (chapter, title) for each block that starts a chapter.

    A candidate is a "Chapter N" line followed by a title line. It is accepted
    when N (as read by the OCR) is the next chapter, or 2-5 past the last one
    with a title matching the table of contents where it lists N; when N is unreadable, a
    title matching the contents for the next chapter is enough.
    """
    out: dict[int, tuple[int, str]] = {}
    last = first_chapter - 1
    for i, b in enumerate(blocks):
        if not b.title_candidate:
            continue
        n, t = b.chapter_head, b.title_candidate
        toc = lambda k: similar(t, titles.get(k, "")) if titles.get(k) else 0.0
        if n is not None and last < n <= last + 5 and (n == last + 1 or n not in titles or toc(n) >= 0.5):
            chap = n  # the OCR number, checked against the contents where it lists n
        elif (n is None or n < 0 or n > last + 5) and toc(last + 1) >= 0.75:
            chap = last + 1  # number unreadable, title matches the next chapter
        else:
            continue
        if chap > last + 1:
            problems.append(f"vol{vol} line {b.line}: chapters {last + 1}-{chap - 1} not found")
        out[i] = (chap, t)
        last = chap
    return out


def parse_volume(text: str, vol: int, first_chapter: int, words: set[str],
                 titles: dict[int, str] | None = None) -> tuple[list[Verse], list[str]]:
    """Return the verses of one volume and a list of problems found.

    Chapters come from chapter_starts; within a chapter a verse is a block
    "N. text" or "N-M. text" whose N continues the numbering (a jump of up to
    6 is accepted after a Sanskrit block and reported as missing verses).
    """
    blocks = blocks_of(text, words)
    problems: list[str] = []
    starts = chapter_starts(blocks, first_chapter, titles or {}, problems, vol)

    start_list = sorted(starts.items())

    def later_starts(i: int) -> set[int]:
        return {c for j, (c, _) in start_list if j > i}

    verses: list[Verse] = []
    chapter, chapter_title = None, ""
    prev_english = True
    mode = None  # "text" | "after" | "notes"
    cur: Verse | None = None
    expected = 1

    for i, b in enumerate(blocks):
        if i in starts:
            chapter, chapter_title = starts[i]
            expected, cur, mode, prev_english = 1, None, None, False
            continue
        if chapter is None or b.chapter_head is not None:
            continue
        if not b.english:
            prev_english = False
            if mode == "text":
                mode = "after"  # Sanskrit of the next verse: text of this one is complete
            continue
        after_sanskrit = not prev_english
        prev_english = True
        m = RE_VERSE.match(b.text)
        a = z = None
        if m:
            a, a_half = int(m.group(1)), bool(m.group(2))
            z, z_half = (int(m.group(3)), bool(m.group(4))) if m.group(3) else (a, a_half)
            if z > a + 40 and str(z).endswith("1") and a <= z // 10:
                z, z_half = z // 10, True  # "13-141": 13-14½
            body_txt = m.group(5)
            label = f"{a}{'½' if a_half else ''}" + (f"-{z}{'½' if z_half else ''}" if m.group(3) else "")
        else:
            # "27 If the 3rd lord ...": the full stop lost in OCR
            m2 = re.match(r"^\s*(\d{1,3})\s+([A-Z(].*)$", b.text, re.S)
            if m2 and int(m2.group(1)) == expected:
                a = z = expected; body_txt = m2.group(2); label = str(a)
        if (a == 1 and after_sanskrit and expected > 4 and chapter + 1 not in later_starts(i)):
            problems.append(f"vol{vol} line {b.line}: verse 1 with no chapter heading, counted as chapter {chapter + 1}")
            chapter, chapter_title, expected, cur = chapter + 1, "", 1, None
        if a is not None and z >= a and z - a <= 40 and (
                a == expected or (after_sanskrit and expected < a <= expected + 6)):
            if a != expected:
                problems.append(f"vol{vol} ch{chapter}: verses {expected}-{a - 1} missing before line {b.line}")
            heading, body = split_heading(body_txt)
            cur = Verse(chapter, a, z, body, label, vol, b.line, chapter_title, heading)
            verses.append(cur)
            expected = z + 1
            mode = "text"
            continue
        if cur is None:
            continue
        n = RE_NOTES.match(b.text)
        if n:
            cur.notes = (cur.notes + " " + b.text[n.end():]).strip()
            mode = "notes"
        elif mode == "text" and not cur.text.endswith(SENTENCE_END):
            cur.text = f"{cur.text} {b.text}"  # verse runs over a page break
        else:
            if mode in ("text", "after") and not cur.notes:
                cur.flags.append("notes_unlabelled")
            cur.notes = (cur.notes + " " + b.text).strip()
            mode = "notes"
    return verses, problems


def toc_titles(text: str) -> dict[int, str]:
    """Chapter titles from the volume's table of contents ("24. EFFECTS OF ... 189")."""
    head = "\n".join(text.splitlines()[:600])
    out: dict[int, str] = {}
    for m in re.finditer(r"^\s*(\d{1,2})\s*[.,]\s+([A-Z][A-Za-z .&'\-()]+?)\s*[\dJ ]*\s*$", head, re.M):
        n, t = int(m.group(1)), m.group(2).strip()
        if sum(c.isupper() for c in t) > len(t) / 2 and n not in out:
            out[n] = " ".join(t.split()).title()
    return out


def report(verses: list[Verse], problems: list[str]) -> str:
    by_ch: dict[int, list[Verse]] = {}
    for v in verses:
        by_ch.setdefault(v.chapter, []).append(v)
    lines = [f"{len(verses)} records, {len(by_ch)} chapters", ""]
    for ch in sorted(by_ch):
        vs = by_ch[ch]
        last = max(v.verse_to for v in vs)
        nnotes = sum(bool(v.notes) for v in vs)
        unl = sum("notes_unlabelled" in v.flags for v in vs)
        lines.append(f"ch {ch:3d}  verses 1-{last:<4d} records {len(vs):4d}  notes {nnotes:4d}"
                     f"  unlabelled {unl:3d}  {vs[0].chapter_title}")
    lines += ["", f"{len(problems)} problems:"] + problems
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vol1", type=Path)
    ap.add_argument("vol2", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--vol2-first-chapter", type=int, default=46)
    a = ap.parse_args(argv)
    words = load_words()
    all_v: list[Verse] = []
    all_p: list[str] = []
    for vol, path, first in ((1, a.vol1, 1), (2, a.vol2, a.vol2_first_chapter)):
        text = path.read_text(errors="replace")
        v, p = parse_volume(text, vol, first, words, toc_titles(text))
        all_v += v
        all_p += p
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "santhanam.jsonl", "w") as f:
        for v in all_v:
            f.write(json.dumps(v.record(), ensure_ascii=False) + "\n")
    rep = report(all_v, all_p)
    (a.out / "santhanam_report.txt").write_text(rep)
    print(rep.split("\n\n")[0])
    print(f"wrote {a.out / 'santhanam.jsonl'}; {len(all_p)} problems in santhanam_report.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
