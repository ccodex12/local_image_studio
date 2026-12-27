$ErrorActionPreference = 'Stop'
py -3.11 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\pip.exe install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Write-Host "Setup complete. Edit .env, then run .\run.ps1" -ForegroundColor Green
