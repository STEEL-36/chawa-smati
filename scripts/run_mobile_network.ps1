# Run BizTrack for phones/tablets on the local network (dynamic web server).
# Usage: .\scripts\run_mobile_network.ps1 [-Port 8080]

param(
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$env:PORT = "$Port"
$env:BIZTRACK_ENV = "production"

Write-Host "Starting BizTrack for mobile/tablet access on port $Port ..."
Write-Host "Open on this PC:     http://127.0.0.1:$Port/"
Write-Host "Open on LAN devices: http://<your-lan-ip>:$Port/"
Write-Host ""
Write-Host "Tip: run 'ipconfig' to find your IPv4 address."
Write-Host "If other devices cannot connect, allow TCP $Port in Windows Firewall (admin):"
Write-Host "  netsh advfirewall firewall add rule name=`"BizTrack $Port`" dir=in action=allow protocol=TCP localport=$Port"
Write-Host ""

python -u main.py
