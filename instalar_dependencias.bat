@echo off
setlocal
where winget >nul 2>nul
if errorlevel 1 (echo Instale Python e MSYS2 manualmente. Veja README.md. & pause & exit /b 1)
echo Este script instala Python e MSYS2, sem Visual Studio.
choice /M "Continuar"
if errorlevel 2 exit /b 0
winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
winget install --id MSYS2.MSYS2 -e --accept-source-agreements --accept-package-agreements
echo Abra MSYS2 UCRT64 e siga os comandos de pacman no README.md.
pause
