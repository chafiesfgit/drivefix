# Registers services that run natively (python manage.py runserver, not in Docker) in Consul,
# so Traefik routes to them too. Run it while Consul is up (docker compose up consul traefik).
# Usage:  .\infra\register-native.ps1 -Services s1,s2,s3 [-Consul http://localhost:8500] [-Address host.docker.internal]
param(
  [string[]]$Services = @('s1', 's2', 's3', 's4', 's5', 's6'),
  [string]$Consul = 'http://localhost:8500',
  [string]$Address = 'host.docker.internal'   # how the Traefik container reaches your PC
)
$names = @{ s1 = 's1-identity'; s2 = 's2-parts'; s3 = 's3-mechanic'; s4 = 's4-towing'; s5 = 's5-payment'; s6 = 's6-notification' }
foreach ($s in $Services) {
  $name = $names[$s]
  $port = 4000 + [int]$s.Substring(1)
  $router = $name
  $body = @{
    ID = "$name-native"; Name = $name; Address = $Address; Port = $port
    Tags = @(
      'traefik.enable=true',
      "traefik.http.routers.$router.rule=PathPrefix(``/$s``)",
      "traefik.http.routers.$router.entrypoints=web",
      "traefik.http.routers.$router.middlewares=$router-strip",
      "traefik.http.middlewares.$router-strip.stripprefix.prefixes=/$s"
    )
    Check = @{ HTTP = "http://${Address}:$port/health"; Interval = '10s'; Timeout = '2s'; DeregisterCriticalServiceAfter = '1m' }
  } | ConvertTo-Json -Depth 5
  Invoke-RestMethod -Method Put -Uri "$Consul/v1/agent/service/register" -Body $body -ContentType 'application/json'
  Write-Host "registered $name -> ${Address}:$port"
}
