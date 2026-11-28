# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""JyotishNet as a desktop app: the workbench in its own window (proof of concept).

One process: the FastAPI service and the web page (built as static files, see
web/next.config.mjs) served together on 127.0.0.1, shown in a native window by
pywebview (Microsoft Edge WebView2 on Windows). Without pywebview or WebView2 it
opens the default browser instead.
"""
