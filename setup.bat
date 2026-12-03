@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
%PY% --version || goto missing
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup.ps1"
if errorlevel 1 goto fail
exit /b 0
:missing
echo Instale Python 3.10+ x64 pelo python.org ou winget install Python.Python.3.12
:fail
echo Falha na preparacao. Leia README.md e a mensagem acima.
pause
exit /b 1
