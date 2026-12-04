# Runs the end-to-end smoke test with the S1 virtual environment's Python.
# Usage:  .\tools\smoke\smoke.ps1 [-Gateway http://localhost:8080]
param([string]$Gateway = '')
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$python = Join-Path $root 'services\s1-identity\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { $python = 'python' }
$arguments = @((Join-Path $PSScriptRoot 'smoke.py'))
if ($Gateway) { $arguments += @('--gateway', $Gateway) }
& $python @arguments
exit $LASTEXITCODE
