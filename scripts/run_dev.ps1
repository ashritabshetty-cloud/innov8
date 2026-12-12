$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PowerShell = (Get-Process -Id $PID).Path
$Scripts = @("start_backend.ps1", "start_frontend.ps1")
foreach ($Script in $Scripts) {
    $Path = Join-Path $PSScriptRoot $Script
    Start-Process -FilePath $PowerShell -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$Path`"") -WorkingDirectory $Root
}
Write-Host "Started two PowerShell windows: backend http://localhost:8000/docs and frontend http://localhost:5173."
