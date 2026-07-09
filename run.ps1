# Starts the Python backend and Vite frontend together.
# Usage: .\run.ps1
# Stop both with Ctrl+C.

$ErrorActionPreference = 'Stop'

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error ".venv not found. Run: pip install -r requirements.txt inside a venv first."
    exit 1
}
if (-not (Test-Path "node_modules")) {
    Write-Error "node_modules not found. Run: npm install"
    exit 1
}

Write-Host "Starting backend  -> http://127.0.0.1:8000" -ForegroundColor Cyan
$backend = Start-Process -FilePath ".venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000" `
    -PassThru -NoNewWindow

Start-Sleep -Milliseconds 800

Write-Host "Starting frontend -> http://localhost:5173/Automated-Warehouse/" -ForegroundColor Cyan
$frontend = Start-Process -FilePath "cmd.exe" `
    -ArgumentList "/c", "npm run dev" `
    -PassThru -NoNewWindow

Write-Host "Both processes running. Press Ctrl+C to stop." -ForegroundColor Green

try {
    while (-not $backend.HasExited -and -not $frontend.HasExited) {
        Start-Sleep -Seconds 1
    }
} finally {
    if (-not $backend.HasExited)  { Stop-Process -Id $backend.Id  -Force -ErrorAction SilentlyContinue }
    if (-not $frontend.HasExited) { Stop-Process -Id $frontend.Id -Force -ErrorAction SilentlyContinue }
    Write-Host "Stopped." -ForegroundColor Yellow
}
