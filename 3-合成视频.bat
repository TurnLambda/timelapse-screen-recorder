@echo off
chcp 65001 >nul
title Timelapse Video Maker
cd /d "%~dp0"

set "PY=%LOCALAPPDATA%\TimelapseRecorder\runtime\Scripts\python.exe"
if exist "%PY%" goto run

set "CFG=%LOCALAPPDATA%\TimelapseRecorder\launcher.txt"
if exist "%CFG%" set /p LAUNCHER=<"%CFG%"
if defined LAUNCHER if exist "%LAUNCHER%" for %%I in ("%LAUNCHER%") do set "PY=%%~dpIpython.exe"
if exist "%PY%" goto run

set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" goto run

where python.exe >nul 2>nul
if not errorlevel 1 set "PY=python.exe"
if not exist "%PY%" (
  echo Python environment not found. Run the install environment script first.
  if not defined TIMELAPSE_NO_PAUSE pause
  exit /b 1
)

:run
"%PY%" make_video.py %*
set "RC=%ERRORLEVEL%"
if not defined TIMELAPSE_NO_PAUSE pause
exit /b %RC%
