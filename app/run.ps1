$ErrorActionPreference = 'Stop'
$appDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $appDir
if (-not (Get-Command uvicorn -ErrorAction SilentlyContinue)) {
    Write-Error 'Install the application requirements first: python -m pip install -r requirements.txt'
}
Write-Host 'Starting CloudGuard locally at http://127.0.0.1:8000'
uvicorn backend.main:app --host 127.0.0.1 --port 8000
