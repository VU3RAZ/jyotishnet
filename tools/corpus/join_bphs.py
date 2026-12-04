"""Join Santhanam's verse records with the Sanskrit of the Jha edition.

Chapters are matched by tools/corpus/bphs_chapter_map.yaml, verses by number
within the chapter. A chapter is marked aligned when the last verse number
agrees in both editions (within 2); elsewhere the numbering may differ and the
Sanskrit is attached for checking only.

Usage:
  python tools/corpus/join_bphs.py --corpus ~/jyotish-corpus/bphs
reads santhanam.jsonl and jha.jsonl there, writes bphs.jsonl and bphs_join_report.txt.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

MAP = Path(__file__).with_name("bphs_chapter_map.yaml")


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def join(santhanam: list[dict], jha: list[dict], chapter_map: list[dict]) -> tuple[list[dict], list[str]]:
    s2j = {r["santhanam"]: r["jha"] for r in chapter_map if r["santhanam"] is not None}
    jha_by = {(v["chapter"], v["verse"]): v for v in jha}
    jha_last: dict[int, int] = {}
    for v in jha:
        jha_last[v["chapter"]] = max(jha_last.get(v["chapter"], 0), v["verse"])
    s_last: dict[int, int] = {}
    for r in santhanam:
        s_last[r["chapter"]] = max(s_last.get(r["chapter"], 0), r["verse_to"])

    out, lines = [], []
    for ch in sorted(s_last):
        j = s2j.get(ch)
        aligned = j is not None and abs(jha_last.get(j, -99) - s_last[ch]) <= 2
        lines.append(f"santhanam {ch:3d} (last {s_last[ch]:4d}) -> jha {j if j else '-':>3} "
                     f"(last {jha_last.get(j, 0) if j else '-':>4})  {'aligned' if aligned else 'CHECK'}")
    shifts = {r["santhanam"]: r.get("shift", []) for r in chapter_map if r["santhanam"] is not None}

    def jv(ch: int, n: int) -> int:
        """Jha's verse number for Santhanam's verse n: chapter rows may give [[from, delta], ...]."""
        d = 0
        for frm, delta in shifts.get(ch, []):
            if n >= frm:
                d = delta
        return n + d

    for r in santhanam:
        j = s2j.get(r["chapter"])
        a, b = jv(r["chapter"], r["verse_from"]), jv(r["chapter"], r["verse_to"])
        found = [jha_by[(j, n)] for n in range(a, b + 1) if (j, n) in jha_by] if j else []
        aligned = j is not None and abs(jha_last.get(j, -99) - s_last[r["chapter"]]) <= 2
        out.append({**r,
                    "jha_ref": f"jha:{j}.{a}" + (f"-{b}" if b != a else "") if j else None,
                    "sanskrit": " ".join(v["sanskrit"] for v in found),
                    "sanskrit_complete": bool(found) and len(found) == b - a + 1,
                    "chapter_aligned": aligned})
    return out, lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, required=True)
    a = ap.parse_args(argv)
    out, lines = join(load(a.corpus / "santhanam.jsonl"), load(a.corpus / "jha.jsonl"),
                      yaml.safe_load(MAP.read_text()))
    with open(a.corpus / "bphs.jsonl", "w") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_al = sum(r["chapter_aligned"] for r in out)
    n_sa = sum(r["chapter_aligned"] and r["sanskrit_complete"] for r in out)
    head = f"{len(out)} records; in aligned chapters {n_al}, with complete Sanskrit {n_sa}"
    (a.corpus / "bphs_join_report.txt").write_text(head + "\n\n" + "\n".join(lines) + "\n")
    print(head)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
