@echo off
title Jarvis Voice AI Desktop Assistant
cd /d "%~dp0"

set "PY_CMD="
if exist "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
) else if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Python\bin\python.exe"
) else (
    where python >nul 2>nul && set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    where py >nul 2>nul && set "PY_CMD=py"
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python nahi mila! Please install Python 3.10+ from python.org
    pause
    exit /b 1
)

echo Starting Jarvis using: %PY_CMD%
"%PY_CMD%" server.py
pause
