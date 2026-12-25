@echo off
chcp 65001 >nul
title KI-Studio einrichten
echo Installiert Blender und ffmpeg (beides kostenlos). Windows fragt eventuell nach einer Erlaubnis.
echo.
winget install -e --id BlenderFoundation.Blender --accept-source-agreements --accept-package-agreements
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0programm\automatik.ps1"
if errorlevel 1 echo ACHTUNG: Die Automatik konnte nicht eingeschaltet werden. Bitte ein Foto schicken.
echo.
echo Fertig. Das Video startet jetzt von selbst.
start "" "%~dp0KI-Buero.html"
start "" /min "%~dp0programm\auto.bat"
pause
