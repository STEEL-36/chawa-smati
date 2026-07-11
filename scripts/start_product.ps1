# Start Chawa Smati as a working product (PostgreSQL + FastAPI + React).

param(
    [switch]$ImportSqlite,
    [int]$Port = 80
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Docker is required. Install Docker Desktop: https://www.docker.com/products/docker-desktop/"
}

function Ensure-DockerDaemon {
    $null = docker info 2>$null
    if ($LASTEXITCODE -eq 0) { return }

    $desktop = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    if (Test-Path $desktop) {
        Write-Host "Starting Docker Desktop..."
        Start-Process $desktop | Out-Null
    } else {
        Write-Error "Docker Desktop is not running. Start it, then run this script again."
    }

    for ($i = 1; $i -le 90; $i++) {
        $null = docker info 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Docker is ready."
            return
        }
        if ($i % 5 -eq 0) { Write-Host "Waiting for Docker ($i/90)..." }
        Start-Sleep -Seconds 2
    }
    Write-Error "Docker did not start in time. Open Docker Desktop manually, wait until it says Running, then retry."
}

Ensure-DockerDaemon

if (-not (Test-Path ".env")) {
    Copy-Item ".env.docker.example" ".env"
    Write-Host "Created .env from .env.docker.example — edit POSTGRES_PASSWORD and JWT_SECRET before public deploy."
}

if ($ImportSqlite -and (Test-Path "zenith.db")) {
    @'
services:
  backend:
    environment:
      SQLITE_URL: sqlite:////import/zenith.db
    volumes:
      - ./zenith.db:/import/zenith.db:ro
    command: ["python", "deploy/docker/entrypoint.py"]
'@ | Set-Content "docker-compose.override.yml"
    Write-Host "Will import zenith.db into PostgreSQL on first start."
}

$env:FRONTEND_PORT = "$Port"
Write-Host "Building and starting Chawa Smati product stack..."
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$healthUrl = "http://127.0.0.1:$Port/api/health"
Write-Host "Waiting for API health at $healthUrl ..."
$healthy = $false
for ($i = 1; $i -le 45; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 5
        if ($resp.StatusCode -eq 200) { $healthy = $true; break }
    } catch {}
    Start-Sleep -Seconds 2
}

Write-Host ""
if ($healthy) {
    Write-Host "Chawa Smati product is running."
} else {
    Write-Host "Stack is still starting — check logs: docker compose logs -f backend frontend"
}
Write-Host "  Local UI:  http://127.0.0.1:$Port/"
Write-Host "  API docs:  http://127.0.0.1:$Port/api/docs"
Write-Host "  Network:   http://<your-lan-ip>:$Port/"
Write-Host ""
Write-Host "First visit: register at /register, then set BIZTRACK_ALLOW_PUBLIC_REGISTER=false in .env"
Write-Host "Logs: docker compose logs -f backend frontend"
