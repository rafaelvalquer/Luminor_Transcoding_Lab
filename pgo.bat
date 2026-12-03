@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\pgo.ps1"
if errorlevel 1 echo Falha no PGO. A build principal permanece disponivel.
pause
