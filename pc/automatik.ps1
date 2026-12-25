$ErrorActionPreference = 'Stop'
$bat = Join-Path $PSScriptRoot 'auto.bat'
$aktion = New-ScheduledTaskAction -Execute $bat
$zeit = New-ScheduledTaskTrigger -Daily -At '10:00'
$regeln = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KI-Studio' -Action $aktion -Trigger $zeit -Settings $regeln -Force | Out-Null
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'KI-Studio.lnk'))
$link.TargetPath = $bat
$link.Arguments = 'weiter'
$link.WindowStyle = 7
$link.Save()
Write-Host 'Automatik ist an: jeden Tag um 10:00 Uhr.'
