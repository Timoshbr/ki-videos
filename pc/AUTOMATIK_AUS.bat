@echo off
schtasks /delete /tn KI-Studio /f
powershell -NoProfile -Command "Remove-Item -ErrorAction SilentlyContinue (Join-Path ([Environment]::GetFolderPath('Startup')) 'KI-Studio.lnk')"
echo Automatik ist aus.
pause
