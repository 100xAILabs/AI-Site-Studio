param([ValidateRange(1, 65535)][int]$Port = 8000)

$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Create backend/.venv and install requirements.txt before starting the API.'
}
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is already in use. Stop the existing API deliberately before restarting."
}

# No reload watcher: edits must not interrupt generation, saves, or database startup.
# Application diagnostics persist in backend/.cache/logs/api-<pid>.log.
Push-Location $PSScriptRoot
try {
    & $pythonPath -u -m uvicorn app.main:app --host 127.0.0.1 --port $Port
    $serverExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $serverExitCode
