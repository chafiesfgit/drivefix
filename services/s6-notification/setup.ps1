# One-time setup for S6 Notification: venv + packages + .env + database + seed.
# Run:  powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Run($exe, $arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $exe $arguments" }
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    $made = $false
    foreach ($v in @("-3.12", "-3.13")) {
        & py $v -m venv .venv 2>$null
        if ($LASTEXITCODE -eq 0) { $made = $true; break }
    }
    if (-not $made) { throw "Python 3.12 or 3.13 is required (py launcher not found)." }
}
$py = ".\.venv\Scripts\python.exe"
Run $py @("-m", "pip", "install", "-r", "requirements.txt")
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host ".env created" }
Run $py @("manage.py", "migrate")
Run $py @("manage.py", "seed")
Write-Host ""
Write-Host "S6 is ready. Next:  powershell -ExecutionPolicy Bypass -File .\run.ps1" -ForegroundColor Green
