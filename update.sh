#!/usr/bin/env bash
# ==========================================================================
#  HomePage — UPDATE  (Linux / macOS / WSL)
#  Run this after every bookmark update:
#    1. Collects any bookmark export you pasted into this ROOT folder into Bk/
#       (export files are moved into Bk/ automatically)
#    2. Re-parses every *.html export inside Bk/ and regenerates the pages
#    3. Rebuilds the search index (data/*.json, data/trees.js, index.html embed)
#    4. Stores every favicon locally in fav/
#    5. Finishes — git commit/push is done manually by you
# ==========================================================================
set -e
cd "$(dirname "$0")"

PY=""
if command -v python3 >/dev/null 2>&1; then PY=python3
elif command -v python >/dev/null 2>&1; then PY=python
else
  echo " [!] Python not found. Run setup.sh first."
  exit 1
fi

echo
echo "================ HomePage update ================"
"$PY" bookmark_parser.py

# ---------- done (git is handled manually) ----------
echo
echo "================ UPDATE DONE ================"
echo "Pages, search index and favicons regenerated locally."
echo "Deploy manually when ready:  git add -A && git commit && git push"
