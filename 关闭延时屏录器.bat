@echo off
setlocal EnableExtensions
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_timelapse.ps1"
set "RC=%ERRORLEVEL%"
if not defined TIMELAPSE_NO_PAUSE pause
exit /b %RC%