$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Backend environment is missing. Run scripts\setup_windows.ps1 first." }
if (-not (Test-Path (Join-Path $Root ".env"))) { throw ".env is missing. Run scripts\setup_windows.ps1 first." }
& $Python --version
if ($LASTEXITCODE -ne 0) { throw "The backend Python environment is broken or belongs to another computer. Run .\scripts\setup_windows.ps1 from the project folder, then start the backend again." }
Write-Host "GreenSched API: http://localhost:8000/docs (Ctrl+C to stop)"
Push-Location $Backend
try { & $Python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 }
finally { Pop-Location }
