#!/usr/bin/env bash
# HomePage - SETUP (Linux / macOS / WSL, run once on a new machine)
#   1. Checks that Python 3 is available
#   2. Creates the folders the updater expects
#   3. Generates the data/search index from whatever is already in Bk/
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
  echo "[ok] Setup complete. Open index.html in your browser."
else
  echo "[i] No exports found yet. Put a bookmark export in Bk/ and run update.sh."
fi
