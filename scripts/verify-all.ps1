$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "=== 1. Local Agent Pytest & Ruff ==="
Push-Location (Join-Path $root "local-agent")
.venv\Scripts\python.exe -m pytest -v
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
.venv\Scripts\ruff.exe check app
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "=== 2. Cloud Backend Pytest & Ruff ==="
Push-Location (Join-Path $root "cloud-backend")
.venv\Scripts\python.exe -m pytest -v
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
.venv\Scripts\ruff.exe check app
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "=== 3. Frontend Build & Vitest ==="
Push-Location (Join-Path $root "frontend")
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
npm test
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "All verification suites passed."
