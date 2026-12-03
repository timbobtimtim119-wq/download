@echo off
cd /d "%~dp0"
title Kick Views
if exist "kick_views.exe" (
  "kick_views.exe"
  exit /b
)
echo  No kick_views.exe here. Run build.bat first.
pause
