param(
    [int]$PreferredPort = 5173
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

function Get-FreePort([int]$Start, [int]$End) {
    for ($p = $Start; $p -le $End; $p++) {
        if ($null -eq (Get-ListeningPid -Port $p)) {
            return $p
        }
    }
    throw "No free port found in range $Start-$End"
}

$root = Split-Path -Parent $PSScriptRoot
$frontendPath = Join-Path $root 'frontend'
if (-not (Test-Path (Join-Path $frontendPath 'package.json'))) {
    throw "Frontend project not found: $frontendPath"
}

$port = if ($null -eq (Get-ListeningPid -Port $PreferredPort)) { $PreferredPort } else { Get-FreePort -Start $PreferredPort -End ($PreferredPort + 20) }

Set-Location $frontendPath
Write-Host "starting frontend on http://127.0.0.1:$port"
Write-Host 'backend API expected at http://127.0.0.1:8000'
npm run dev -- --host 127.0.0.1 --port $port --strictPort
