# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Start the desktop app: python -m jyotishnet_desktop [--browser | --serve PORT]."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from .server import make_app

TITLE = "JyotishNet"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_ready(url: str, timeout: float = 30.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=1):
                return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("The JyotishNet server did not start.")


WINDOW = (1360, 900)
MARGIN = (80, 120)           # room for the taskbar and the window's own frame


def window_size(screens) -> tuple[int, int, bool]:
    """The window's size on the main screen: the full workbench where it fits with room
    to spare, else as large as the screen (maximized), never off its edges."""
    try:
        s = screens[0]
        sw, sh = int(s.width), int(s.height)
    except Exception:                      # no screen information: the default size
        return (*WINDOW, False)
    if sw >= WINDOW[0] + MARGIN[0] and sh >= WINDOW[1] + MARGIN[1]:
        return (*WINDOW, False)
    return (max(420, min(WINDOW[0], sw - MARGIN[0])), max(600, min(WINDOW[1], sh - MARGIN[1])), True)


def _screens(webview) -> list:
    try:
        return list(webview.screens)
    except Exception:
        return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jyotishnet", description="JyotishNet workbench")
    ap.add_argument("--browser", action="store_true", help="open in the default browser, not a window")
    ap.add_argument("--serve", type=int, metavar="PORT", help="only serve on 127.0.0.1:PORT (for tests)")
    args = ap.parse_args(argv)
    # A windowed Windows program has no console: give logging and print somewhere to go.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))

    app = make_app()
    port = args.serve or free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    if args.serve:
        server.run()
        return 0
    threading.Thread(target=server.run, daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    wait_ready(url)
    try:
        if args.browser:
            raise ImportError
        import webview
        width, height, maximized = window_size(_screens(webview))
        webview.create_window(TITLE, url, width=width, height=height, maximized=maximized,
                              min_size=(420, 600), background_color="#f3ebdc", text_select=True)
        webview.start(private_mode=False)     # keeps localStorage (language, events) between runs
    except Exception:                          # no pywebview or no WebView2: the browser instead
        webbrowser.open(url)
        print(f"JyotishNet is open in your browser at {url}. Close this window to stop it.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    server.should_exit = True
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
