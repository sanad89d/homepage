@echo off
:: ==========================================================================
::  HomePage - UPDATE  (Windows)
::  Run this after every bookmark update:
::    1. Collects any bookmark export pasted into this ROOT folder into Bk\
::       (export files are moved into Bk\ automatically)
::    2. Re-parses every *.html export inside Bk\ and regenerates pages
::    3. Rebuilds search/data (data/*.json, data/trees.js, index.html embed)
::    4. Downloads/stores favicons locally in fav\icons\
::    5. Local only - git commit/push is done manually by you
:: ==========================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

:: pick whatever python launcher exists
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo  [!] Python not found. Run setup.bat first.
    pause
    exit /b 1
)
echo  [ok] Using %PY%

if not exist Bk mkdir Bk
if not exist data mkdir data
if not exist fav\icons mkdir fav\icons

echo.
echo ================ HomePage update ================
%PY% bookmark_parser.py
if errorlevel 1 (
    echo  [!] Parser failed - nothing changed by git.
    pause
    exit /b 1
)

echo.
echo ================ UPDATE DONE ================
echo  Pages, search index, deep links and favicons regenerated locally.
echo  Verify: open index.html (or any bookmark page) in your browser.
echo  Deploy manually when ready:  git add -A ^&^& git commit -m "Bookmark update" ^&^& git push
echo.
pause