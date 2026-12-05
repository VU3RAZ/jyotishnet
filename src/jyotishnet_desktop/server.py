# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""The page and the API from one server: /api/* is the FastAPI service, the rest the
static web build (web/out, or the copy bundled into the desktop program)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles


def web_dir() -> Path:
    """The static web build: next to the program when bundled, else web/out in the repo."""
    if os.environ.get("JYOTISHNET_WEB_DIR"):
        return Path(os.environ["JYOTISHNET_WEB_DIR"])
    if getattr(sys, "frozen", False):                       # PyInstaller bundle
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "web"
    return Path(__file__).resolve().parents[2] / "web" / "out"


def data_dir() -> Path:
    """Where saved charts live: %APPDATA%\\JyotishNet on Windows, else the usual place."""
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "JyotishNet"
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "jyotishnet"


def make_app() -> Starlette:
    os.environ.setdefault("JYOTISHNET_DB", str(data_dir() / "jyotishnet.db"))
    os.environ.setdefault("JYOTISHNET_LLM_SETTINGS", str(data_dir() / "llm.json"))   # the Model dialog
    from jyotishnet_api.main import app as api       # after JYOTISHNET_DB is set
    web = web_dir()
    if not (web / "index.html").exists():
        raise SystemExit(f"The web build is missing ({web}). Run: cd web && JYOTISHNET_STATIC=1 npx next build")
    return Starlette(routes=[Mount("/api", app=api), Mount("/", app=StaticFiles(directory=web, html=True))])
