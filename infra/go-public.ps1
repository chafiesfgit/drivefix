# Puts DriveFix online from this PC, for free, with one public https link.
#   powershell -ExecutionPolicy Bypass -File .\infra\go-public.ps1
#   add  -Rebuild  after changing the frontend code (it never touches the data)
# Run it again after every PC restart: the data stays, only the public link changes.
# What it does:
#   1. starts the Docker containers that already exist. It NEVER recreates them: a new service container loads the
#      demo data again and erases what people added. Containers are created only when they do not exist yet.
#   2. serves the frontend on http://localhost:4173 (built only when needed)
#      (/s1 ... /s6 are forwarded to the gateway, so visitors only need the one link)
#   3. opens a free Cloudflare quick tunnel and prints the public link (https://....trycloudflare.com)
# The link works while this PC, Docker and the two windows stay on.
# Stop and KEEP the data: close the two windows, then   docker compose -f infra/docker-compose.yml stop
# Do not use  down  or  up --build : both lead to new containers, so to the demo data again.
param([switch]$Rebuild)

$ErrorActionPreference = 'Continue'   # docker writes normal messages on stderr; exit codes are checked instead
$root = Split-Path $PSScriptRoot -Parent
$frontend = Join-Path $root 'frontend'
$compose = Join-Path $root 'infra\docker-compose.yml'
$local = Join-Path $root 'tools\local'
$infraCopy = Join-Path $env:USERPROFILE '.drivefix\infra'
New-Item -ItemType Directory -Force $local | Out-Null

Write-Host '1/3  Starting the backend (Docker)...'
$version = docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0 -or -not $version) { Write-Warning 'Docker is not running. Start Docker Desktop, wait for "Engine running", then run this again.'; exit 1 }

$expected = @(docker compose -f $compose config --services).Count
$ids = @(docker compose -f $compose ps -aq)
if ($LASTEXITCODE -ne 0) { Write-Warning 'docker compose failed. Read the error above.'; exit 1 }

# Docker sometimes cannot see the D: drive, so the config files are mounted from copies on C:.
# If Windows cleaned one of those copies, put it back before the container that needs it starts.
foreach ($id in $ids) {
  foreach ($src in @(docker inspect $id --format '{{range .Mounts}}{{println .Source}}{{end}}')) {
    if ($src -match '(?:[\\/]infra-c|[\\/]\.drivefix[\\/]infra)[\\/](.+)$') {
      $original = Join-Path $root (Join-Path 'infra' $Matches[1])
      if (-not (Test-Path $src) -and (Test-Path $original)) {
        New-Item -ItemType Directory -Force (Split-Path $src -Parent) | Out-Null
        Copy-Item $original $src -Recurse
        Write-Host "  restored $src"
      }
    }
  }
}

if ($ids.Count -ge $expected) {
  docker compose -f $compose start
} else {
  if ($ids.Count -gt 0) { Write-Warning "Only $($ids.Count) of $expected containers exist. Creating the missing ones (a missing service starts with the demo data)." }
  else { Write-Host '  First start: creating the containers with the demo data (the first time can take 10 minutes)...' }
  New-Item -ItemType Directory -Force $infraCopy | Out-Null
  foreach ($d in 'traefik', 'rabbitmq', 'prometheus', 'grafana', 'postgres') { Copy-Item (Join-Path $root "infra\$d") $infraCopy -Recurse -Force }
  $p = $infraCopy.Replace('\', '/')
  $override = Join-Path $infraCopy 'override.yml'
  [IO.File]::WriteAllText($override, @"
services:
  traefik:
    volumes: ["$p/traefik/traefik.yml:/etc/traefik/traefik.yml:ro"]
  rabbitmq:
    volumes: ["$p/rabbitmq/enabled_plugins:/etc/rabbitmq/enabled_plugins:ro"]
  prometheus:
    volumes: ["$p/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro"]
  grafana:
    volumes:
      - "$p/grafana/provisioning:/etc/grafana/provisioning:ro"
      - "$p/grafana/dashboards:/var/lib/grafana/dashboards:ro"
  postgres:
    volumes:
      - "$p/postgres/init-databases.sql:/docker-entrypoint-initdb.d/init-databases.sql:ro"
"@)
  docker compose -f $compose -f $override up -d --no-recreate
}
if ($LASTEXITCODE -ne 0) { Write-Warning 'docker compose failed. Read the error above.'; exit 1 }

Write-Host 'Waiting for the six services on http://localhost:8080 ...'
$waiting = 1..6
for ($i = 0; $i -lt 60 -and $waiting; $i++) {
  $waiting = @($waiting | Where-Object { (curl.exe -s -o NUL -m 5 -w '%{http_code}' "http://localhost:8080/s$_/health") -ne '200' })
  if ($waiting) { Start-Sleep 3 }
}
if ($waiting) { Write-Warning "Not answering yet: $(($waiting | ForEach-Object { "s$_" }) -join ', '). Check: docker compose -f infra/docker-compose.yml ps -a" }
else { Write-Host '  s1 to s6 are up.' }

Write-Host '2/3  Frontend...'
if ($Rebuild -or -not (Test-Path (Join-Path $frontend 'dist\index.html'))) {
  Push-Location $frontend
  if (-not (Test-Path 'node_modules')) { npm install }
  # Public mode: every call goes to this same site; vite preview forwards /s1 ... /s6 to the gateway.
  # (Variables set here win over frontend/.env and .env.local, and only last for this build.)
  $env:VITE_USE_MOCKS = 'false'
  foreach ($n in 1..6) { Set-Item "env:VITE_S$($n)_URL" "/s$n/api/v1" }
  npm run build
  $built = $LASTEXITCODE
  Pop-Location
  if ($built -ne 0) { Write-Warning 'Frontend build failed. Read the error above.'; exit 1 }
}
function Test-Site { (curl.exe -s -o NUL -m 5 -w '%{http_code}' 'http://localhost:4173/') -eq '200' }
if (Test-Site) { Write-Host '  The site is already running on http://localhost:4173' }
else {
  Start-Process powershell -WorkingDirectory $frontend -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='DriveFix site :4173 (keep open)'; npx vite preview"
  for ($i = 0; $i -lt 30 -and -not (Test-Site); $i++) { Start-Sleep 2 }
  if (-not (Test-Site)) { Write-Warning 'The site does not answer on http://localhost:4173. Read the "DriveFix site" window.'; exit 1 }
}

Write-Host '3/3  Public link (Cloudflare tunnel, free, no account)...'
$cf = Get-Command cloudflared -ErrorAction SilentlyContinue
if ($cf) { $cfExe = $cf.Source } else {
  $cfExe = Join-Path $local 'cloudflared.exe'
  if (-not (Test-Path $cfExe)) {
    Write-Host 'Downloading cloudflared (once)...'
    try { $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile "$cfExe.part" -UseBasicParsing -ErrorAction Stop; Move-Item "$cfExe.part" $cfExe }
    catch { Write-Warning "Download failed: $($_.Exception.Message)"; exit 1 }
  }
}
$log = Join-Path $local 'cloudflared.log'
$running = @(Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" | Where-Object { $_.CommandLine -match 'localhost:4173' })
if ($running) { Write-Host '  The tunnel is already running.' }
else {
  if (Test-Path $log) { Move-Item $log "$log.old" -Force }
  Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='DriveFix public link (keep open)'; & '$cfExe' tunnel --url http://localhost:4173 --logfile '$log'"
}
$url = $null
for ($i = 0; $i -lt 30 -and -not $url; $i++) {
  if (Test-Path $log) {
    $m = Select-String -Path $log -Pattern 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com' | Select-Object -Last 1
    if ($m) { $url = $m.Matches[0].Value }
  }
  if (-not $url) { Start-Sleep 2 }
}

Write-Host ''
if (-not $url) { Write-Warning 'No public link found. Read the "DriveFix public link" window.'; exit 1 }
$open = $false
for ($i = 0; $i -lt 12 -and -not $open; $i++) {
  # asks Cloudflare's DNS directly: Windows may remember for some minutes that a brand new name did not exist
  $open = (curl.exe -s -o NUL -m 15 --doh-url https://1.1.1.1/dns-query -w '%{http_code}' "$url/s1/health") -eq '200'
  if (-not $open) { Start-Sleep 5 }
}
Write-Host '============================================================'
Write-Host "  PUBLIC LINK:  $url" -ForegroundColor Green
Write-Host '============================================================'
if (-not $open) { Write-Warning 'The link does not answer yet. Wait some minutes, or try it from a phone; if it still fails, close the "DriveFix public link" window and run this again.' }
Write-Host 'Send that link to your friends and your professor. Keep the two DriveFix windows open.'
Write-Host 'OTP codes for new sign-ups:  docker compose -f infra/docker-compose.yml logs -f s1-identity'
Write-Host 'Stop and keep the data:      docker compose -f infra/docker-compose.yml stop     (never: down, up --build)'
