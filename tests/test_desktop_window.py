# SPDX-License-Identifier: AGPL-3.0-or-later
"""The desktop window never opens larger than the screen."""
from types import SimpleNamespace as S

from jyotishnet_desktop.__main__ import window_size


def test_large_screen_gets_the_full_workbench():
    assert window_size([S(width=1920, height=1080)]) == (1360, 900, False)


def test_laptop_screen_opens_maximized_within_its_edges():
    w, h, maximized = window_size([S(width=1366, height=768)])
    assert maximized and w <= 1366 and h <= 768


def test_small_screen():
    w, h, maximized = window_size([S(width=1024, height=768)])
    assert maximized and w <= 1024 and h <= 768


def test_no_screen_information():
    assert window_size([]) == (1360, 900, False)
