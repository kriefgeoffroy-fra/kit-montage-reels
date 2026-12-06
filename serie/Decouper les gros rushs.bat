@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0decouper-rushs.ps1"
echo.
echo Fini. Vous pouvez fermer cette fenetre.
pause
