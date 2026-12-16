#!/usr/bin/env bash
# ==========================================================================
#  HomePage - UPDATE  (Linux / macOS / WSL)
#  Run this after every bookmark update:
#    1. Collects any bookmark export pasted into this ROOT folder into Bk/
#       (export files are moved into Bk/ automatically)
#    2. Re-parses every *.html export inside Bk/ and regenerates pages
#    3. Rebuilds search/data (data/*.json, data/trees.js, index.html embed)
#    4. Downloads/stores favicons locally in fav/icons/
#    5. Local only - git commit/push is done manually by you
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
echo " [ok] Using $($PY --version 2>&1)"

mkdir -p Bk data fav/icons

echo
echo "================ HomePage update ================"
"$PY" bookmark_parser.py

echo
echo "================ UPDATE DONE ================"
echo "Pages, search index, deep links and favicons regenerated locally."
echo "Verify: open index.html (or any bookmark page) in your browser."
echo "Deploy manually when ready:  git add -A && git commit -m \"Bookmark update\" && git push"