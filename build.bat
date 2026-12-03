@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Kick Views Builder
color 0B

echo.
echo  ================================================================
echo   Kick Views  -  one-file build
echo   (everything inside the .exe - no extra files needed)
echo  ================================================================
echo.

echo  [*]  Checking Python...

set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY=%LocalAppData%\Programs\Python\Python311\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python310\python.exe" set "PY=%LocalAppData%\Programs\Python\Python310\python.exe"
if not defined PY if exist "C:\Python312\python.exe" set "PY=C:\Python312\python.exe"
if not defined PY if exist "C:\Python311\python.exe" set "PY=C:\Python311\python.exe"

if not defined PY (
  echo  [ERR] Python not found.
  echo        Download: https://www.python.org/downloads/
  echo        Tick "Add python.exe to PATH" during install.
  echo.
  pause
  exit /b 1
)

%PY% --version
if errorlevel 1 (
  echo  [ERR] Python failed to run: %PY%
  pause
  exit /b 1
)
echo  [OK]  %PY%
echo.

echo  [*]  Installing build tools...
%PY% -m pip install --upgrade pip -q
%PY% -m pip install "requests>=2.31.0" "pyinstaller>=6.0.0" -q
if errorlevel 1 (
  echo  [ERR] pip install failed
  pause
  exit /b 1
)
echo  [OK]  ready
echo.

echo  [*]  Cleaning old build...
if exist "kick_views.exe"  del /f /q "kick_views.exe"
if exist "build"           rmdir /s /q "build"
if exist "dist"            rmdir /s /q "dist"
if exist "kick_views.spec" del /f /q "kick_views.spec"
echo  [OK]
echo.

echo  [*]  Building kick_views.exe ...
echo       packing requests + all deps INSIDE the exe
echo       this takes 30-90 seconds
echo.

REM --collect-all requests pulls certifi, urllib3, charset_normalizer, idna
REM so the exe needs ZERO external files and ZERO pip at runtime
%PY% -m PyInstaller --noconfirm --onefile --console --name kick_views --clean ^
  --collect-all requests ^
  --collect-all certifi ^
  --collect-all urllib3 ^
  --collect-all charset_normalizer ^
  --collect-all idna ^
  --hidden-import bootstrap ^
  --hidden-import shared_license ^
  kick_views.py bootstrap.py shared_license.py

if errorlevel 1 (
  echo.
  echo  [ERR] Build failed - read the errors above
  pause
  exit /b 1
)

if exist "dist\kick_views.exe" copy /y "dist\kick_views.exe" ".\kick_views.exe" >nul

if not exist "kick_views.exe" (
  echo  [ERR] kick_views.exe missing after build
  pause
  exit /b 1
)

echo.
echo  [*]  Cleaning temp build folders...
if exist "build"           rmdir /s /q "build"
if exist "dist"            rmdir /s /q "dist"
if exist "kick_views.spec" del /f /q "kick_views.spec"

for %%A in ("kick_views.exe") do set SIZE=%%~zA
echo.
echo  ================================================================
echo   DONE
echo   kick_views.exe  (%SIZE% bytes)
echo.
echo   Give ONLY this .exe to your Discord.
echo   No .py files. No requirements.txt. No folders.
echo   First run asks for a license key, then works offline.
echo  ================================================================
echo.
pause
endlocal
