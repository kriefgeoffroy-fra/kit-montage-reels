@echo off
title Installation de WanGP
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0WanGP\installer-wangp.ps1"
echo.
echo Fini : le journal est dans WanGP\installation.log. Vous pouvez fermer cette fenetre.
pause
