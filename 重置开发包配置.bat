@echo off
setlocal
set "CFG=%LOCALAPPDATA%\TimelapseRecorder\config.json"
if not exist "%CFG%" goto NOT_FOUND
choice /M "Delete the development package config"
if errorlevel 2 goto CANCELLED
del /Q "%CFG%"
echo Configuration reset.
pause
exit /b 0
:NOT_FOUND
echo No development package config was found.
pause
exit /b 0
:CANCELLED
echo Cancelled.
exit /b 0
