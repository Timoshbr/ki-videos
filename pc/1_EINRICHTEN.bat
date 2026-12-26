@echo off
chcp 65001 >nul
title KI-Studio einrichten
echo Installiert Blender und ffmpeg (beides kostenlos). Windows fragt eventuell nach einer Erlaubnis.
echo.
winget install -e --id BlenderFoundation.Blender --accept-source-agreements --accept-package-agreements
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
echo.
echo Fertig. Das Video startet jetzt.
call "%~dp02_VIDEO_MACHEN.bat"
