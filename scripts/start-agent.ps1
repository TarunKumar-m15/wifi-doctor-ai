param(
    [string]$AllowedOrigins = "http://localhost:5173,http://127.0.0.1:5173,https://wifi-doctor-ai.vercel.app"
)

$ErrorActionPreference = "Stop"
$agentDir = Join-Path $PSScriptRoot "..\local-agent"
Set-Location $agentDir

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment with uv..."
    uv sync --python 3.12
}

if ($PSBoundParameters.ContainsKey("AllowedOrigins")) {
    $env:LOCAL_AGENT_ALLOWED_ORIGINS = $AllowedOrigins
}

Write-Host "Starting Wi-Fi Doctor AI Local Agent (configured host/port via .env or defaults)"
if ($env:LOCAL_AGENT_ALLOWED_ORIGINS) {
    Write-Host "Allowed origins override: $($env:LOCAL_AGENT_ALLOWED_ORIGINS)"
} else {
    Write-Host "Allowed origins: using .env or LocalAgentSettings defaults"
}
.venv\Scripts\python.exe run_agent.py
