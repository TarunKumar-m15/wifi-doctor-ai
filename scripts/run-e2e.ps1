$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

$env:LOCAL_AGENT_ALLOWED_ORIGINS = "http://127.0.0.1:4173,http://localhost:4173"
$env:CLOUD_ALLOWED_ORIGINS = "http://127.0.0.1:4173,http://localhost:4173"
$env:GROQ_API_KEY = ""

$agentProc = $null
$cloudProc = $null
$webProc = $null

function Wait-HttpReady {
    param([string]$Url, [int]$Retries = 30)
    for ($i = 0; $i -lt $Retries; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Milliseconds 400
        }
    }
    throw "Timed out waiting for $Url"
}

try {
    $agentPy = Join-Path $root "local-agent\.venv\Scripts\python.exe"
    $cloudPy = Join-Path $root "cloud-backend\.venv\Scripts\python.exe"
    $frontendDir = Join-Path $root "frontend"

    $agentProc = Start-Process -FilePath $agentPy -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787" -WorkingDirectory (Join-Path $root "local-agent") -PassThru -WindowStyle Hidden
    $cloudProc = Start-Process -FilePath $cloudPy -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory (Join-Path $root "cloud-backend") -PassThru -WindowStyle Hidden
    $webProc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npx vite preview --host 127.0.0.1 --port 4173 --strictPort" -WorkingDirectory $frontendDir -PassThru -WindowStyle Hidden

    Wait-HttpReady "http://127.0.0.1:8787/api/v1/health"
    Wait-HttpReady "http://127.0.0.1:8000/api/v1/health"
    Wait-HttpReady "http://127.0.0.1:4173"

    Push-Location $frontendDir
    npx playwright test
    $ec = $LASTEXITCODE
    Pop-Location
    exit $ec
}
finally {
    foreach ($p in @($webProc, $cloudProc, $agentProc)) {
        if ($p -and -not $p.HasExited) {
            & taskkill /T /F /PID $p.Id 2>$null | Out-Null
        }
    }
}
