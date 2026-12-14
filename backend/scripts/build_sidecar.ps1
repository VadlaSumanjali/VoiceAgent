# Build the Python FastAPI backend into a standalone Windows sidecar executable using PyInstaller.
$ErrorActionPreference = "Stop"

$BackendRoot = Split-Path -Parent $PSScriptRoot
Push-Location $BackendRoot

try {
    $Python = Join-Path $BackendRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $Python)) {
        throw "Backend virtual environment not found at $Python"
    }

    & $Python -m pip install pyinstaller
    & $Python -m PyInstaller `
        --noconfirm `
        --onedir `
        --windowed `
        --name "assistant-backend" `
        --paths "." `
        --hidden-import "uvicorn.logging" `
        --hidden-import "uvicorn.loops.auto" `
        --hidden-import "uvicorn.protocols.http.auto" `
        --hidden-import "uvicorn.lifespan.on" `
        "app\run_sidecar.py"

    Write-Output "Built sidecar in $BackendRoot\dist\assistant-backend"
}
finally {
    Pop-Location
}
