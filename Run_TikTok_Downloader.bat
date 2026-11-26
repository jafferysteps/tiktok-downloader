@echo off
title TikTok Downloader
cd /d "%~dp0"

echo ===================================================
echo     Starting TikTok Video & Account Downloader
echo ===================================================
echo.

:: Check for Python installation
where python >nul 2>nul
if %errorlevel% neq 0 (
    where py >nul 2>nul
    if %errorlevel% neq 0 (
        echo [ERROR] Python is not found on your system!
        echo Please install Python 3.10+ from https://www.python.org/downloads/
        echo Make sure to check "Add Python to PATH" during installation.
        echo.
        pause
        exit /b 1
    ) else (
        set PYTHON_CMD=py
    )
) else (
    set PYTHON_CMD=python
)

:: Ensure required packages are present
echo Checking dependencies...
%PYTHON_CMD% -m pip install -r requirements.txt --quiet --disable-pip-version-check

:: Launch GUI
echo Launching Application...
start "" %PYTHON_CMD% main.py --gui

exit /b 0
