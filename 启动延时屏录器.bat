@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Timelapse Recorder
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch_timelapse.ps1"
exit /b %ERRORLEVEL%
