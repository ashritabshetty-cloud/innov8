$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Get-Command python -ErrorAction SilentlyContinue
$PythonPath = if ($Python) { $Python.Source } else { $null }
$PythonLauncher = Get-Command py -ErrorAction SilentlyContinue
$Npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
$UserPython313 = Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"
if (Test-Path -LiteralPath $UserPython313) {
    $PythonPath = $UserPython313
} elseif ($PythonLauncher) {
    try {
        $LauncherVersion = & $PythonLauncher.Source -3.13 --version 2>&1
        if ($LASTEXITCODE -eq 0) {
            $PythonPath = (& $PythonLauncher.Source -3.13 -c "import sys; print(sys.executable)").Trim()
        }
    } catch {
        # Fall back to the Python executable already resolved from PATH.
    }
}
if (-not $PythonPath) { throw "Python was not found. Install Python 3.10 through 3.13 and add it to PATH." }
$PythonVersionOutput = (& $PythonPath --version 2>&1) -join " "
$PythonVersionMatch = [regex]::Match($PythonVersionOutput, "Python\s+(\d+\.\d+)")
if (-not $PythonVersionMatch.Success) { throw "Could not determine the Python version from $PythonPath." }
$PythonVersion = [version]$PythonVersionMatch.Groups[1].Value
if ($PythonVersion -lt [version]"3.10" -or $PythonVersion -ge [version]"3.14") {
    throw "This project's pinned scientific packages require Python 3.10 through 3.13. Install Python 3.13 and run setup again. Found $PythonVersion."
}
Write-Host "Using Python $PythonVersion at $PythonPath"
if (-not $Npm) { throw "Node.js/npm was not found. Install Node.js 20 LTS and add it to PATH." }

if (-not (Test-Path (Join-Path $Root ".env"))) {
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env")
    Write-Host "Created .env from .env.example. Check DATABASE_URL before continuing."
}

$Backend = Join-Path $Root "backend"
$VenvPython = Join-Path $Backend ".venv\Scripts\python.exe"
Write-Host "=== Setting up Python environment and backend dependencies ==="
if (Test-Path $VenvPython) {
    $VenvIsHealthy = $false
    try {
        & $VenvPython --version 1>$null 2>$null
        $VenvIsHealthy = $LASTEXITCODE -eq 0
    } catch {
        $VenvIsHealthy = $false
    }
    if (-not $VenvIsHealthy) {
        $OldVenv = Join-Path $Backend (".venv-old-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
        Move-Item -LiteralPath (Join-Path $Backend ".venv") -Destination $OldVenv
        Write-Host "Moved the virtual environment from another computer to $OldVenv"
    }
}
if (-not (Test-Path $VenvPython)) { & $PythonPath -m venv (Join-Path $Backend ".venv") }
if ($LASTEXITCODE -ne 0) { throw "Could not create Python virtual environment." }
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip." }
& $VenvPython -m pip install -r (Join-Path $Backend "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed." }

Write-Host "=== Generating baseline data and training the local model ==="
& $VenvPython (Join-Path $Root "scripts\generate_baseline_data.py")
if ($LASTEXITCODE -ne 0) { throw "Baseline dataset generation failed." }
& $VenvPython (Join-Path $Root "scripts\train_models.py")
if ($LASTEXITCODE -ne 0) { throw "Model training failed." }

Write-Host "=== Installing frontend dependencies ==="
Push-Location (Join-Path $Root "frontend")
try {
    & npm.cmd install
    if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
} finally { Pop-Location }

Write-Host "=== Configuring local database ==="
$DatabaseUrl = (Get-Content (Join-Path $Root ".env") | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1) -replace '^\s*DATABASE_URL\s*=\s*', ''
if ($DatabaseUrl -match '^sqlite:') {
    Write-Host "SQLite local-demo mode selected. The backend creates its tables automatically at startup."
} else {
    Push-Location $Backend
    try {
        & $VenvPython -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw "Database migration failed. Check the database service and DATABASE_URL in .env." }
    } finally { Pop-Location }
}

Write-Host "Setup complete. Open two PowerShell windows and run scripts\start_backend.ps1 and scripts\start_frontend.ps1."
