# Industry-standard mobile/tablet build targets for BizTrack (Flet).
# Usage: .\scripts\build_mobile.ps1 {web|apk|aab|all}

param(
    [Parameter(Position = 0)]
    [ValidateSet("web", "apk", "aab", "all")]
    [string]$Target = "web"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

if (-not (Get-Command flet -ErrorAction SilentlyContinue)) {
    Write-Error "Flet CLI not found. Install: pip install 'flet==0.84.0'"
}

if (-not (Test-Path "assets\icon.png")) {
    Write-Host "Generating PWA / store icon..."
    python scripts\generate_pwa_icon.py
}

switch ($Target) {
    "web" {
        Write-Host "Building installable PWA (static web bundle)..."
        flet build web --yes
        Write-Host "Output: build\web\  — host behind HTTPS for Add to Home Screen."
    }
    "apk" {
        Write-Host "Building Android APK (sideload / testing)..."
        flet build apk --yes
        Write-Host "Output: build\apk\"
    }
    "aab" {
        Write-Host "Building Android App Bundle (Google Play)..."
        flet build aab --yes
        Write-Host "Output: build\aab\"
    }
    "all" {
        & $MyInvocation.MyCommand.Path web
        & $MyInvocation.MyCommand.Path apk
    }
}

Write-Host "Done."
