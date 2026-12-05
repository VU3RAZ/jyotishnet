# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Model settings saved by the program (the desktop app's "Model" dialog).

Order: an environment variable (JYOTISHNET_LLM_URL, _MODEL, _KEY, _TIMEOUT) wins, then
the saved settings, then the default. Saving is possible only when JYOTISHNET_LLM_SETTINGS
names the settings file (the desktop app sets it to llm.json in its data folder).

The key is never written in plain text and never returned to the browser:
- remembered: on Windows, encrypted for this Windows user (DPAPI) in llm.key beside the
  settings; elsewhere a remembered key is refused and the key is kept for this session;
- not remembered: kept in memory until the program closes.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

_session_key: str | None = None
DPAPI = sys.platform == "win32"


def settings_path() -> Path | None:
    p = os.environ.get("JYOTISHNET_LLM_SETTINGS")
    return Path(p) if p else None


def _key_path() -> Path | None:
    p = settings_path()
    return p.with_name("llm.key") if p else None


def load() -> dict:
    """The saved url, model and timeout (only those that are set)."""
    p = settings_path()
    if not p or not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: d[k] for k in ("url", "model", "timeout") if d.get(k) not in (None, "")}


def saved_key() -> str | None:
    if _session_key:
        return _session_key
    kp = _key_path()
    if not (DPAPI and kp and kp.exists()):
        return None
    try:
        return _unprotect(base64.b64decode(kp.read_bytes())).decode("utf-8")
    except Exception:                      # another user's or a damaged file: no key
        return None


def key_state() -> str:
    """"none", "session" (until the program closes) or "remembered"."""
    if _session_key:
        return "session"
    kp = _key_path()
    return "remembered" if DPAPI and kp and kp.exists() else "none"


def save(url: str | None, model: str | None, timeout: float | None) -> None:
    p = settings_path()
    if not p:
        raise PermissionError("model settings cannot be saved here (JYOTISHNET_LLM_SETTINGS is not set)")
    p.parent.mkdir(parents=True, exist_ok=True)
    d = {k: v for k, v in (("url", url), ("model", model), ("timeout", timeout)) if v not in (None, "")}
    p.write_text(json.dumps(d, indent=1), encoding="utf-8")


def set_key(key: str | None, remember: bool) -> None:
    """Set (or with None clear) the key."""
    global _session_key
    kp = _key_path()
    _session_key = None
    if kp and kp.exists():
        kp.unlink()
    if not key:
        return
    if remember and DPAPI and kp:
        kp.parent.mkdir(parents=True, exist_ok=True)
        kp.write_bytes(base64.b64encode(_protect(key.encode("utf-8"))))
    else:
        _session_key = key


def reset() -> None:
    """Back to the default: no saved settings, no key."""
    set_key(None, False)
    p = settings_path()
    if p and p.exists():
        p.unlink()


# --- Windows DPAPI (CryptProtectData for the current user), through ctypes -----------------

def _blob(data: bytes):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    return BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf, BLOB


def _crypt(fn_name: str, data: bytes) -> bytes:
    import ctypes
    blob_in, _keep, BLOB = _blob(data)
    blob_out = BLOB()
    fn = getattr(ctypes.windll.crypt32, fn_name)
    # both take (in, description, entropy, reserved, prompt, flags, out); 0x1 = CRYPTPROTECT_UI_FORBIDDEN
    if not fn(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out)):
        raise OSError(f"{fn_name} failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _protect(data: bytes) -> bytes:
    return _crypt("CryptProtectData", data)


def _unprotect(data: bytes) -> bytes:
    return _crypt("CryptUnprotectData", data)
