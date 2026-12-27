$ErrorActionPreference = 'Stop'
if (-not (Test-Path .venv\Scripts\uvicorn.exe)) { Write-Host 'Run .\setup.ps1 first.' -ForegroundColor Yellow; exit 1 }
& .\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
