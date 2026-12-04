"""Parser for the OCR text of Santhanam's BPHS (tools/corpus/parse_santhanam.py).

The sample below is made up in the book's layout; it holds no text of the book.
"""

import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "parse_santhanam", Path(__file__).parents[1] / "tools/corpus/parse_santhanam.py")
P = importlib.util.module_from_spec(spec)
sys.modules["parse_santhanam"] = P  # dataclasses look the module up
spec.loader.exec_module(P)

WORDS = set("""the a of in is be will if lord native wealth happy house first second third
effects strong weak planet good bad and with notes he it this gives results also when
dasa during there gain loss from position""".split())

SAMPLE = """
Chapter 6

Effects Of Lords

qrof ftft q sftefa i

1. EFFECTS OF FIRST LORD (upto sloka 3) : If the lord is in the first, the native will be happy.

Notes : This gives wealth.

STTcT tffpT: 1

2. If the lord is in the second, the
native will be

Chapter 6

101

happy with wealth.

*ra**a: i

3 If the lord is in the third, he will be strong.

He will be happy.

smtTir sTtcft i

5-6. If the lord is in the house the native will be weak.

Notes : Also when strong:

1. gain of wealth.
2. loss of position.

jtt I

7-91, There will be gain and wealth in the dasa.

Chapter 7

The Next Lords

wNi* i

1. If the lord is strong, the native will be happy.
"""


def parse():
    return P.parse_volume(SAMPLE, vol=1, first_chapter=6, words=WORDS)


def test_verses_and_ids():
    verses, problems = parse()
    assert [v.id for v in verses] == [
        "santhanam:6.1", "santhanam:6.2", "santhanam:6.3", "santhanam:6.5-6",
        "santhanam:6.7-9½", "santhanam:7.1"]
    assert problems == ["vol1 ch6: verses 4-4 missing before line 31"]


def test_heading_notes_and_page_break():
    v = {x.id: x for x in parse()[0]}
    first = v["santhanam:6.1"]
    assert first.heading == "EFFECTS OF FIRST LORD (upto sloka 3)"
    assert first.text == "If the lord is in the first, the native will be happy."
    assert first.notes == "This gives wealth."
    # a verse running over a page break, with running head and page number removed
    assert v["santhanam:6.2"].text == "If the lord is in the second, the native will be happy with wealth."
    # full stop lost in OCR; following paragraph without "Notes :" is kept apart
    assert v["santhanam:6.3"].notes == "He will be happy."
    assert "notes_unlabelled" in v["santhanam:6.3"].flags
    # a numbered list inside the notes does not start verses
    assert "1. gain of wealth." in v["santhanam:6.5-6"].notes


def test_chapter_titles():
    verses, _ = parse()
    assert verses[0].chapter_title == "Effects Of Lords"
    assert verses[-1].chapter == 7 and verses[-1].chapter_title == "The Next Lords"


def test_sanskrit_ocr_is_not_english():
    assert not P.is_english("qrof ftft q sftefa i", WORDS)
    assert P.is_english("If the lord is in the first", WORDS)
