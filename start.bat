@echo off
setlocal
cd /d "%~dp0"
if defined LUMINOR_MINGW_BIN if exist "%LUMINOR_MINGW_BIN%\gcc.exe" set "PATH=%LUMINOR_MINGW_BIN%;%PATH%"
where gcc.exe >nul 2>nul
if errorlevel 1 if exist "C:\tools\mingw64\bin\gcc.exe" set "PATH=C:\tools\mingw64\bin;%PATH%"
where gcc.exe >nul 2>nul
if errorlevel 1 if exist "C:\msys64\ucrt64\bin\gcc.exe" set "PATH=C:\msys64\ucrt64\bin;%PATH%"
where py >nul 2>nul
if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 goto prepare
if not exist "build\bin\lab-baseline.exe" goto prepare
if not exist "build\bin\lab-candidate.exe" goto prepare
if not exist "build\validation.json" goto prepare
if not exist "build\bin\lab-profile.exe" goto prepare
if not exist "build\bin\lab-candidate-profile.exe" goto prepare
%PY% -c "import json; import sys; from presets import VERSION; sys.exit(json.load(open('build/validation.json')).get('version')!=VERSION)"
if errorlevel 1 goto prepare
goto run
:prepare
call setup.bat
if errorlevel 1 exit /b 1
:run
%PY% server.py
if errorlevel 1 pause
