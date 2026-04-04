param(
    [switch]$TakeOverPort = $false
)

$ErrorActionPreference = 'Stop'

function Get-ListeningPid([int]$Port) {
    $line = netstat -ano | Select-String ":$Port" | Where-Object { $_.Line -match 'LISTENING' } | Select-Object -First 1
    if (-not $line) {
        return $null
    }
    $parts = ($line.Line -replace '\s+', ' ').Trim().Split(' ')
    return [int]$parts[-1]
}

function Is-BackendHealthy() {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/v1/health/live' -TimeoutSec 4
        return ($resp.StatusCode -eq 200)
    }
    catch {
        return $false
    }
}

$root = Split-Path -Parent $PSScriptRoot
$backendPath = Join-Path $root 'backend'
$pythonPath = Join-Path $backendPath '.venv\Scripts\python.exe'

if (-not (Test-Path $pythonPath)) {
    throw "Backend python not found: $pythonPath"
}

$existingPid = Get-ListeningPid -Port 8000
if ($null -ne $existingPid) {
    if (Is-BackendHealthy) {
        Write-Host "backend already running on 8000 (PID $existingPid), reuse this instance"
        exit 0
    }

    if (-not $TakeOverPort) {
        throw "Port 8000 is occupied by PID $existingPid and not healthy. Rerun with -TakeOverPort to replace it."
    }

    Write-Host "killing conflicting PID $existingPid on port 8000"
    Stop-Process -Id $existingPid -Force
    Start-Sleep -Milliseconds 800
}

Set-Location $backendPath
Write-Host 'starting backend on http://127.0.0.1:8000'
& $pythonPath -m uvicorn app.main:app --app-dir $backendPath --host 127.0.0.1 --port 8000
