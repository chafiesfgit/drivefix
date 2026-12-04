# Starts every backend service that has been set up (S1 to S6), each in its own window.
# Services without a .venv are skipped with a hint. S6 also gets its event worker when RABBITMQ_URL is set in its .env.
# Usage:  powershell -ExecutionPolicy Bypass -File .\services\start-all.ps1
$services = @(
  @{ Dir = 's1-identity';     Port = 4001; Title = 'S1 Identity (OTP codes here)' },
  @{ Dir = 's2-parts';        Port = 4002; Title = 'S2 Parts' },
  @{ Dir = 's3-mechanic';     Port = 4003; Title = 'S3 Mechanic' },
  @{ Dir = 's4-towing';       Port = 4004; Title = 'S4 Towing' },
  @{ Dir = 's5-payment';      Port = 4005; Title = 'S5 Payment' },
  @{ Dir = 's6-notification'; Port = 4006; Title = 'S6 Notification' }
)
foreach ($s in $services) {
  $dir = Join-Path $PSScriptRoot $s.Dir
  if (-not (Test-Path (Join-Path $dir '.venv'))) {
    Write-Warning "$($s.Dir) is not set up. Run once:  cd `"$dir`" ; powershell -ExecutionPolicy Bypass -File .\setup.ps1"
    continue
  }
  Start-Process powershell -WorkingDirectory $dir -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='DriveFix $($s.Title) :$($s.Port)'; .\run.ps1"
  Write-Host "started $($s.Dir) on :$($s.Port)"
}
$s6env = Join-Path $PSScriptRoot 's6-notification\.env'
if ((Test-Path $s6env) -and (Select-String -Path $s6env -Pattern '^RABBITMQ_URL=\S+' -Quiet)) {
  Start-Process powershell -WorkingDirectory (Join-Path $PSScriptRoot 's6-notification') -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='DriveFix S6 event worker'; .\run.ps1 -Worker"
  Write-Host 'started the S6 event worker'
}
Write-Host ''
Write-Host 'Check everything with:  .\tools\smoke\smoke.ps1'
