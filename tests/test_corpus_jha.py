"""Parser for the Devanagari OCR of the Jha BPHS edition, and the join with Santhanam.

The sample is made up in the edition's layout (verses, Hindi commentary,
chapter opening and closing lines); it holds no text of the book.
"""

import importlib.util
import sys
from pathlib import Path


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).parents[1] / f"tools/corpus/{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


J = load("parse_sanskrit_jha")
JOIN = load("join_bphs")

SAMPLE = """
अथ परीक्षाफलाध्यायः ॥ २ ॥
रामो वनं गच्छति सीतया सह लक्ष्मणेन ।
भरतो राज्यं पालयति पादुकाभ्यां सदा ॥ १ ॥
यदि राम वन में जाए तो सीता और लक्ष्मण साथ होते हैं ॥ १ ॥
कृष्णो गोकुले वसति गोपालैः सह नित्यम्‌ ।
यमुनातीरे वेणुं वादयति मधुरं सदा ॥ २ ॥
अर्जुनो धनुर्धारी रथे तिष्ठति युद्धे ।
कृष्णः सारथिः तस्य गीतां वदति धीमान्‌ ॥ ४ ॥
इति परीक्षाफलाध्यायः समाप्तः ॥ २ ॥
अथ अन्याध्यायः ॥ ३ ॥
शिवः कैलासे वसति पार्वत्या सह नित्यम्‌ ।
गङ्गा जटायां तस्य चन्द्रः शिरसि शोभते ॥ १ ॥
"""


def test_verses_chapters_and_commentary():
    verses, problems = J.parse(SAMPLE)
    assert [v["id"] for v in verses] == ["jha:2.1", "jha:2.2", "jha:2.4", "jha:3.1"]
    assert verses[0]["sanskrit"].startswith("रामो वनं") and verses[0]["sanskrit"].endswith("॥ 1 ॥")
    assert "हैं" not in " ".join(v["sanskrit"] for v in verses)  # Hindi commentary left out
    assert verses[3]["chapter_title"] == "अन्याध्यायः"
    assert any("verses 3-3 missing" in p for p in problems)


def test_join_by_chapter_map():
    jha, _ = J.parse(SAMPLE)
    santhanam = [
        {"id": "santhanam:1.1", "chapter": 1, "verse_from": 1, "verse_to": 2},
        {"id": "santhanam:1.4", "chapter": 1, "verse_from": 4, "verse_to": 4},
    ]
    out, report = JOIN.join(santhanam, jha, [{"santhanam": 1, "jha": 2}])
    assert out[0]["jha_ref"] == "jha:2.1-2" and out[0]["sanskrit_complete"] and out[0]["chapter_aligned"]
    assert out[1]["sanskrit"].startswith("अर्जुनो")
    assert "aligned" in report[0]


def test_chapter_map_file_is_one_to_one():
    import yaml
    rows = yaml.safe_load(JOIN.MAP.read_text())
    s = [r["santhanam"] for r in rows if r["santhanam"] is not None]
    j = [r["jha"] for r in rows if r["jha"] is not None]
    assert len(s) == len(set(s)) == 97 and len(j) == len(set(j)) == 98
    assert {"santhanam": 24, "jha": 25} in rows
