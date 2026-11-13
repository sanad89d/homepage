@echo off
:: ==========================================================================
::  HomePage — UPDATE  (Windows)
::  Run this after every bookmark update:
::    1. Collects any bookmark export you pasted into this ROOT folder into Bk\
::       (export files are moved into Bk\ automatically)
::    2. Re-parses every *.html export inside Bk\ and regenerates the pages
::    3. Rebuilds the search index (data\*.json, data\trees.js, index.html embed)
::    4. Stores every favicon locally in fav\
::    5. Finishes — git commit/push is done manually by you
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

echo.
echo ================ HomePage update ================
%PY% bookmark_parser.py
if errorlevel 1 (
    echo  [!] parser failed — nothing pushed.
    pause
    exit /b 1
)

:: ---------- done (git is handled manually) ----------
echo.
echo ================ UPDATE DONE ================
echo  Pages, search index and favicons regenerated locally.
echo  Deploy manually when ready:  git add -A ^&^& git commit ^&^& git push
echo.
pause
