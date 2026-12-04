# Start S6 Notification on all interfaces (port from .env, default 4006).
# Add -Worker to start the RabbitMQ consumer instead (needs RABBITMQ_URL in .env).
param([switch]$Worker)
Set-Location $PSScriptRoot
if ($Worker) {
    & .\.venv\Scripts\python.exe manage.py consume_events
    exit $LASTEXITCODE
}
$port = "4006"
if (Test-Path ".env") {
    $line = Select-String -Path ".env" -Pattern '^PORT=(\d+)' | Select-Object -First 1
    if ($line) { $port = $line.Matches[0].Groups[1].Value }
}
& .\.venv\Scripts\python.exe manage.py runserver "0.0.0.0:$port"
