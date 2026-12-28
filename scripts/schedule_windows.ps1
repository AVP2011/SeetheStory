# Daily build at 08:00. If the PC was off or asleep, it starts once the PC is next available
# (Windows waits about 10 minutes first). You must be signed in to Windows.
# Run from the project folder:  powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1
param([string]$At = "08:00")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute (Join-Path $root "scripts\run_daily.bat") -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "VideoFactory" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Scheduled 'VideoFactory' daily at $At."
