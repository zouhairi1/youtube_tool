@echo off
rem One-time setup: double-click this file once, then use start_app.bat every time.
cd /d "%~dp0"
title Nerd Uncovered - setup
echo.
echo ============================================
echo   Nerd Uncovered - setup (10 to 15 minutes)
echo   Keep this window open until it says DONE.
echo ============================================
echo.

rem ---------- 1. Python 3.11
set "PY="
py -3.11 --version >nul 2>&1 && set "PY=py -3.11"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python311\python.exe""
if not defined PY (
    echo [1/5] Installing Python 3.11...
    winget install -e --id Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements
    if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python311\python.exe""
)
if not defined PY (
    echo.
    echo !! Python could not be installed automatically.
    echo    Install Python 3.11 from https://www.python.org/downloads/ ^(check "Add to PATH"^), then run setup.bat again.
    pause
    exit /b 1
)
echo [1/5] Python OK

rem ---------- 2. Libraries
if not exist ".venv\Scripts\python.exe" (
    echo [2/5] Creating the app environment...
    %PY% -m venv .venv
)
echo [2/5] Installing the libraries ^(the longest step^)...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo !! Installing the libraries failed. Check your internet and run setup.bat again.
    pause
    exit /b 1
)
echo [2/5] Libraries OK

rem ---------- 3. FFmpeg (Whisper uses it to read audio)
where ffmpeg >nul 2>&1
if errorlevel 1 if not exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*" (
    echo [3/5] Installing FFmpeg...
    winget install -e --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements
)
echo [3/5] FFmpeg OK

rem ---------- 4. Gemini key
if not exist ".env" (
    echo.
    echo [4/5] You need a free Gemini key: open https://aistudio.google.com/apikey
    echo       sign in with Google, click "Create API key", copy it.
    set /p "GKEY=Paste your Gemini key here, then press Enter: "
    call echo GEMINI_API_KEY=%%GKEY%%> .env
)
echo [4/5] Gemini key saved in .env

rem ---------- 5. Claude Code (optional, writes the best scripts)
set "HAS_CLAUDE="
where claude >nul 2>&1 && set "HAS_CLAUDE=1"
if exist "%USERPROFILE%\.local\bin\claude.exe" set "HAS_CLAUDE=1"
if not defined HAS_CLAUDE (
    echo.
    echo [5/5] Claude writes the best scripts, but it needs a Claude Pro account.
    set /p "WANT=Install Claude Code now? (y/n): "
    call :claude
)
echo [5/5] Claude step done

echo.
echo ============================================
echo   DONE. Now double-click start_app.bat
echo ============================================
pause
exit /b 0

:claude
if /i not "%WANT%"=="y" (
    echo       Skipped: Gemini will write the scripts.
    exit /b 0
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"
echo.
echo       Claude opens now: follow the steps to sign in with your Claude account,
echo       then type /exit and press Enter to come back here.
"%USERPROFILE%\.local\bin\claude.exe"
exit /b 0
