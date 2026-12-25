@echo off
chcp 65001 >nul
title KI-Studio rechnet - Fenster offen lassen
cd /d "%~dp0.."
if /i "%~1"=="weiter" set "NUR_WEITER=1"
set "BLENDER="
for /d %%D in ("%ProgramFiles%\Blender Foundation\Blender *") do if exist "%%D\blender.exe" set "BLENDER=%%D\blender.exe"
if not defined BLENDER exit /b
"%BLENDER%" -b --factory-startup --python programm\studio.py
