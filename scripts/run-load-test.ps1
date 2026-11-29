$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

$env:GROQ_API_KEY = ""
$env:CLOUD_RATE_LIMIT_GENERAL_PER_MIN = "50000"
$env:CLOUD_RATE_LIMIT_AI_PER_MIN = "50000"

$cloudProc = $null
$errLog = Join-Path $env:TEMP "wifi-doctor-cloud-k6-err.log"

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
    if (Test-Path $errLog) { Get-Content $errLog | Write-Host }
    throw "Timed out waiting for $Url"
}

try {
    $cloudPy = Join-Path $root "cloud-backend\.venv\Scripts\python.exe"
    $cloudProc = Start-Process -FilePath $cloudPy -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning" -WorkingDirectory (Join-Path $root "cloud-backend") -RedirectStandardError $errLog -PassThru -WindowStyle Hidden

    Wait-HttpReady "http://127.0.0.1:8000/api/v1/health"
    k6 run (Join-Path $root "load-tests\cloud_load_test.js")
    exit $LASTEXITCODE
}
finally {
    if ($cloudProc -and -not $cloudProc.HasExited) {
        & taskkill /T /F /PID $cloudProc.Id 2>$null | Out-Null
    }
}
