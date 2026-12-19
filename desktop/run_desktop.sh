#!/usr/bin/env bash
# macOS / Linux: run the desktop app from source.
cd "$(dirname "$0")/.."
python3 -m pip install -r desktop/requirements-desktop.txt
python3 desktop/desktop.py
