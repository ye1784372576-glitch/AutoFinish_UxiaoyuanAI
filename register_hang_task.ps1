# register_hang_task.ps1 -- register/remove the weekly "hang on course page" scheduled task
# ASCII only on purpose (PowerShell 5.1 mis-parses non-BOM UTF-8).
# Usage:
#   powershell -ExecutionPolicy Bypass -File register_hang_task.ps1            # install
#   powershell -ExecutionPolicy Bypass -File register_hang_task.ps1 -Remove    # uninstall
param(
    [switch]$Remove,
    [int]$Minutes = 30,
    [string]$TaskName = "Uxiaoyuan_Hang",
    [string]$StartTime = "19:00"
)
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$cmd = Join-Path $dir "run_hang.cmd"

if ($Remove) {
    schtasks /Delete /TN $TaskName /F
    Write-Host "removed $TaskName"
    exit 0
}

if (-not (Test-Path $cmd)) { throw "run_hang.cmd not found: $cmd" }

$tr = "`"$cmd`" $Minutes"
schtasks /Create /TN $TaskName /TR $tr /SC WEEKLY /D MON,WED,FRI /ST $StartTime /F
Write-Host "installed $TaskName -> $tr (Mon/Wed/Fri $StartTime, $Minutes min each)"
schtasks /Query /TN $TaskName /FO LIST
