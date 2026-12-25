@echo off
chcp 65001 >nul
title KI-Studio rechnet - Fenster offen lassen
cd /d "%~dp0"
set "BLENDER="
for /d %%D in ("%ProgramFiles%\Blender Foundation\Blender *") do if exist "%%D\blender.exe" set "BLENDER=%%D\blender.exe"
if not defined BLENDER (
  echo Blender fehlt. Bitte zuerst 1_EINRICHTEN doppelklicken.
  pause
  exit /b
)
echo Das Video wird erstellt. Zum Anhalten dieses Fenster schliessen - beim naechsten Start geht es weiter.
start "" "KI-Buero.html"
"%BLENDER%" -b --factory-startup --python programm\studio.py
pause
