#!/usr/bin/env bash
# ==========================================================================
#  HomePage - SETUP  (Linux / macOS / WSL, run once on a new machine)
#    1. Checks that Python 3 is available
#    2. Creates the folders the updater expects
#    3. Generates pages/search data from whatever is already in Bk/
#
#  After setup, use update.sh whenever you add a new bookmark export.
# ==========================================================================
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[!] Python 3 is required (standard library only, no pip packages)." >&2
  echo "    Install it from https://www.python.org/downloads/ then run this again." >&2
  exit 1
fi
echo "[ok] Using $(python3 --version)"

mkdir -p Bk data fav/icons

echo "[i] Generating pages / search data ..."
if python3 bookmark_parser.py; then
  echo
  echo "[ok] Setup complete."
  echo "    Open index.html to view the homepage."
  echo "    Next time: paste export, run update.sh, then deploy manually with git."
else
  echo
  echo "[i] No bookmark export found yet."
  echo "    Put a browser bookmark export in this folder (or Bk/), then run update.sh."
fi