$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $projectRoot "run.bat"

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "Could not find run.bat in $projectRoot"
}

Push-Location -LiteralPath $projectRoot
try {
    & $launcher
} finally {
    Pop-Location
}
