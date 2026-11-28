# SPDX-License-Identifier: AGPL-3.0-or-later
# PyInstaller recipe for the JyotishNet desktop app (proof of concept).
# Build the web page first:  cd web && JYOTISHNET_STATIC=1 npx next build
# Then, from the repository root:  pyinstaller packaging/jyotishnet.spec
# Result: dist/JyotishNet/ (JyotishNet.exe on Windows), a folder build for quick start-up.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
WEB = ROOT / "web" / "out"
assert (WEB / "index.html").exists(), "build the static web page first (see the top of this file)"

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(WEB), "web"), *collect_data_files("jyotishnet_engine")],
    hiddenimports=[*collect_submodules("uvicorn"), *collect_submodules("jyotishnet_api"),
                   *collect_submodules("jyotishnet_engine"), "webview"],
    excludes=["tkinter", "pytest", "hypothesis"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="JyotishNet",
          console=False, icon=str(ROOT / "packaging" / "jyotishnet.ico") if (ROOT / "packaging" / "jyotishnet.ico").exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, name="JyotishNet")
