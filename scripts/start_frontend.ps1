$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Frontend = Join-Path $Root "frontend"
if (-not (Test-Path (Join-Path $Frontend "node_modules"))) { throw "Frontend dependencies are missing. Run scripts\setup_windows.ps1 first." }
Write-Host "GreenSched web app: http://localhost:5173 (Ctrl+C to stop)"
Push-Location $Frontend
try { & npm.cmd run dev -- --host 127.0.0.1 }
finally { Pop-Location }
