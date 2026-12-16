@echo off
:: ==========================================================================
::  HomePage - SETUP  (Windows, run once on a new machine)
::    1. Checks that Python 3 is available (installs with winget if needed)
::    2. Creates the folders the updater expects
::    3. Generates pages/search data from whatever is already in Bk\
::
::  After setup, use update.bat whenever you add a new bookmark export.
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
    echo.
    echo  [i] No bookmark export found yet.
    echo      Paste a browser bookmark export into this folder (or Bk\), then run update.bat.
) else (
    echo.
    echo  [ok] Setup complete.
    echo      Open index.html to view the homepage.
    echo      Next time: paste export, run update.bat, then deploy manually with git.
)
pause