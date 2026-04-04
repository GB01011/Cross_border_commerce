param(
    [switch]$KillConflictingProcess = $false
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

function Test-HttpJson([string]$Url) {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 4
        if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300) {
            return @{ ok = $true; body = $resp.Content }
        }
        return @{ ok = $false; body = "HTTP $($resp.StatusCode)" }
    }
    catch {
        return @{ ok = $false; body = $_.Exception.Message }
    }
}

Write-Host '== Dev Preflight =='

$backendPid = Get-ListeningPid -Port 8000
if ($null -eq $backendPid) {
    Write-Host '[backend] port 8000 is free'
}
else {
    Write-Host "[backend] port 8000 is occupied by PID $backendPid"
    $live = Test-HttpJson -Url 'http://127.0.0.1:8000/api/v1/health/live'
    if ($live.ok) {
        Write-Host '[backend] health/live is OK; existing backend can be reused'
        $caps = Test-HttpJson -Url 'http://127.0.0.1:8000/api/v1/health/capabilities'
        if ($caps.ok) {
            Write-Host '[backend] health/capabilities is available'
        }
        else {
            Write-Host "[backend] health/capabilities probe failed: $($caps.body)"
        }
    }
    else {
        Write-Host "[backend] port 8000 responds abnormally: $($live.body)"
        if ($KillConflictingProcess) {
            Write-Host "[backend] killing conflicting PID $backendPid"
            Stop-Process -Id $backendPid -Force
        }
    }
}

$frontendPid = Get-ListeningPid -Port 5173
if ($null -eq $frontendPid) {
    Write-Host '[frontend] port 5173 is free'
}
else {
    Write-Host "[frontend] port 5173 is occupied by PID $frontendPid"
}

Write-Host 'Preflight finished.'
