@echo off
:: ==========================================================================
::  HomePage - SETUP  (Windows, run once on a new machine)
::    1. Checks that Python 3 is available (installs it with winget if needed)
::    2. Creates the folders the updater expects
::    3. Generates the data/search index from whatever is already in Bk\
:: ==========================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo  [i] Python not found - installing Python 3 with winget ...
    winget install --id Python.Python.3.13 -e --accept-source-agreements --accept-package-agreements
    echo  [!] Close this window, reopen it, then run setup.bat again.
    pause
    exit /b 1
)
echo  [ok] Using %PY%

if not exist Bk mkdir Bk
if not exist data mkdir data
if not exist fav\icons mkdir fav\icons

echo  [i] Generating pages / search data ...
%PY% bookmark_parser.py
if errorlevel 1 (
    echo  [i] No exports found yet. Paste a bookmark export into Bk\ and run update.bat.
) else (
    echo  [ok] Setup complete. Double-click index.html to open your homepage.
)
pause
