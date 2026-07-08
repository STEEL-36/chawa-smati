#!/usr/bin/env python3
"""Compute GitHub / security / deployment readiness scores."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHECKS: list[tuple[str, int, str, Path | None]] = [
    ("README.md", 5, "github", ROOT / "README.md"),
    ("LICENSE", 5, "github", ROOT / "LICENSE"),
    ("SECURITY.md", 5, "github", ROOT / "SECURITY.md"),
    ("CONTRIBUTING.md", 3, "github", ROOT / "CONTRIBUTING.md"),
    (".gitignore with .env.example exception", 8, "github", ROOT / ".gitignore"),
    (".env.example", 4, "github", ROOT / ".env.example"),
    ("GitHub workflows", 8, "github", ROOT / ".github" / "workflows" / "ci.yml"),
    ("Issue/PR templates", 4, "github", ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"),
    ("Dependabot", 3, "github", ROOT / ".github" / "dependabot.yml"),
    ("Logo asset", 5, "github", ROOT / "assets" / "chawa_smati_logo.png"),
    ("DEPLOYMENT.md", 5, "deploy", ROOT / "docs" / "DEPLOYMENT.md"),
    ("Docker Compose", 8, "deploy", ROOT / "docker-compose.yml"),
    ("Dockerfile", 5, "deploy", ROOT / "Dockerfile"),
    ("preflight_prod.py", 5, "deploy", ROOT / "scripts" / "preflight_prod.py"),
    ("nginx example", 4, "deploy", ROOT / "deploy" / "nginx" / "biztrack.conf.example"),
    ("verify_security.py", 8, "security", ROOT / "scripts" / "verify_security.py"),
    ("Security pytest suite", 6, "security", ROOT / "tests" / "conftest.py"),
    (".gitleaks.toml", 5, "security", ROOT / ".gitleaks.toml"),
    (".semgrep.yml", 4, "security", ROOT / ".semgrep.yml"),
    ("CodeQL workflow", 4, "security", ROOT / ".github" / "workflows" / "codeql.yml"),
    ("github_preflight.py", 4, "security", ROOT / "scripts" / "github_preflight.py"),
]


def _gitignore_ok() -> bool:
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    return "!.env.example" in gi and ".env" in gi


def main() -> int:
    scores = {"github": 0, "security": 0, "deploy": 0}
    maxes = {"github": 0, "security": 0, "deploy": 0}
    missing: list[str] = []

    for name, pts, category, path in CHECKS:
        maxes[category] += pts
        ok = False
        if path is None:
            ok = False
        elif name.startswith(".gitignore"):
            ok = path.is_file() and _gitignore_ok()
        else:
            ok = path.is_file()
        if ok:
            scores[category] += pts
        else:
            missing.append(f"{category}: {name}")

    # Bonus: scripts pass locally
    for script, bonus_cat, bonus_pts in [
        ("scripts/github_preflight.py", "security", 5),
        ("scripts/verify_security.py", "security", 5),
    ]:
        maxes[bonus_cat] += bonus_pts
        try:
            r = subprocess.run(
                [sys.executable, str(ROOT / script)],
                cwd=ROOT,
                capture_output=True,
                timeout=120,
            )
            if r.returncode == 0:
                scores[bonus_cat] += bonus_pts
            else:
                missing.append(f"{bonus_cat}: {script} failed")
        except Exception as exc:
            missing.append(f"{bonus_cat}: {script} ({exc})")

    def pct(cat: str) -> int:
        return int(round(100 * scores[cat] / maxes[cat])) if maxes[cat] else 0

    github = pct("github")
    security = pct("security")
    deploy = pct("deploy")
    overall_security_risk = "Low" if security >= 85 else "Low–Medium" if security >= 70 else "Medium"

    print("Readiness scores\n")
    print(f"  GitHub readiness:      {github} / 100")
    print(f"  Security posture:      {security} / 100  (repo risk: {overall_security_risk})")
    print(f"  Deployment readiness:  {deploy} / 100")
    if missing:
        print("\nGaps:")
        for m in missing:
            print(f"  - {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
