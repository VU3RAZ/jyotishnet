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
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jyotishnet_engine import classical  # noqa: E402
from jyotishnet_engine.classical_writer import llm_settings, write  # noqa: E402
from jyotishnet_engine.chart import build_chart  # noqa: E402
from jyotishnet_engine.timeutil import BirthData  # noqa: E402
from jyotishnet_engine.yogas import Context  # noqa: E402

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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--golden")
    ap.add_argument("--date")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--tz", default="Asia/Kolkata")
    ap.add_argument("--endpoint", default=llm_settings()["url"],
                    help="OpenAI-compatible server (default: JYOTISHNET_LLM_URL; model and key from "
                         "JYOTISHNET_LLM_MODEL and JYOTISHNET_LLM_KEY)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--prompt-only", action="store_true")
    a = ap.parse_args(argv)

    name, chart = chart_from_args(a)
    ctx = Context.from_chart(chart)
    matches = classical.match(ctx)
    used = classical.for_reading(matches)
    if a.prompt_only:
        from jyotishnet_engine.classical_writer import build_prompt
        print(build_prompt(used))
        return 0
    w = write(used, a.endpoint)
    prompt, text, meta, report = w["prompt"], w["text"], w["meta"], w["check"]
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
