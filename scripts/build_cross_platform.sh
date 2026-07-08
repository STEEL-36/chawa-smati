#!/usr/bin/env bash
# Cross-platform Flet builds for BizTrack (see https://flet.dev/docs/publish/).
# Prereqs: Flutter SDK on PATH, `pip install flet` (match flet== in requirements.txt).
# Dependencies: flet build prefers requirements.txt in this directory when present.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

usage() {
  echo "Usage: $0 {web|apk|aab|ipa|all-web-apk}"
  echo "  web        — static web bundle (deploy behind HTTPS in production)"
  echo "  apk|aab    — Android (SDK + signing for store)"
  echo "  ipa        — iOS (requires macOS, Xcode, Apple Developer team)"
  echo "  all-web-apk — web then apk"
  exit 1
}

[[ $# -ge 1 ]] || usage
command -v flet >/dev/null || { echo "Install Flet: pip install 'flet==0.84.0'"; exit 1; }

case "$1" in
  web)   flet build web --yes ;;
  apk)   flet build apk --yes ;;
  aab)   flet build aab --yes ;;
  ipa)   flet build ipa --yes ;;
  all-web-apk)
    flet build web --yes
    flet build apk --yes
    ;;
  *) usage ;;
esac

echo "Build output is under build/ (see Flet publish docs)."
