$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "backend python not found: $python"
}

Write-Host '== Batch10 Acceptance ==' -ForegroundColor Cyan

Write-Host '[1/3] run regression script' -ForegroundColor Yellow
& $python (Join-Path $root 'backend\scripts\batch10_regression.py')
if ($LASTEXITCODE -ne 0) {
    throw 'batch10 regression failed'
}

Write-Host '[2/3] validate openapi contract' -ForegroundColor Yellow
& $python (Join-Path $root 'backend\scripts\validate_openapi_contract.py')
if ($LASTEXITCODE -ne 0) {
    throw 'openapi contract validation failed'
}

Write-Host '[3/3] run stress test (skip if backend not running)' -ForegroundColor Yellow
& $python (Join-Path $root 'backend\scripts\batch10_stress.py') --base-url http://127.0.0.1:8000 --endpoint /api/v1/health/live --duration 15 --concurrency 10 --skip-if-unreachable
if ($LASTEXITCODE -ne 0) {
    throw 'batch10 stress test failed'
}

Write-Host 'Batch10 acceptance completed.' -ForegroundColor Green
