#!/usr/bin/env python3
"""Pre-push checks — ensure repo is safe for GitHub."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILURES: list[str] = []
WARNINGS: list[str] = []

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|password|token|private[_-]?key)\s*=\s*['\"][^'\"]{8,}['\"]"),
    re.compile(r"(?i)postgresql\+psycopg://[^:]+:[^@]+@"),
    re.compile(r"(?i)AKIA[0-9A-Z]{16}"),  # AWS access key
    re.compile(r"(?i)sk-[a-zA-Z0-9]{20,}"),  # OpenAI-style
]

NEVER_COMMIT = [
    ".env",
    "zenith.db",
    "biztrack.db",
    "uploads",
    "invoices",
    "account_documents",
    ".venv",
    ".cursor",
]

ALLOWED_EXAMPLE = {".env.example", ".env.docker.example"}


def fail(msg: str) -> None:
    FAILURES.append(msg)


def warn(msg: str) -> None:
    WARNINGS.append(msg)


def _git_ignored(rel: str) -> bool:
    try:
        r = subprocess.run(
            ["git", "check-ignore", "-q", rel],
            cwd=ROOT,
            capture_output=True,
        )
        return r.returncode == 0
    except OSError:
        return False


def _git_tracked(rel: str) -> bool:
    try:
        r = subprocess.run(
            ["git", "ls-files", "--error-unmatch", rel],
            cwd=ROOT,
            capture_output=True,
        )
        return r.returncode == 0
    except OSError:
        return False


def check_never_commit_paths() -> None:
    for rel in NEVER_COMMIT:
        p = ROOT / rel
        if not p.exists():
            continue
        if _git_tracked(rel):
            fail(f"Tracked by git (must be removed): {rel}")
            continue
        if not _git_ignored(rel):
            fail(f"Exists but NOT in .gitignore: {rel}")


def check_env_example_tracked_pattern() -> None:
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    if "!.env.example" not in gi:
        fail(".gitignore must include !.env.example exception")
    if ".env" not in gi:
        fail(".gitignore must ignore .env")


def check_no_real_env_committed() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    text = env.read_text(encoding="utf-8", errors="replace")
    weak = ("change-this", "changeme", "placeholder", "example")
    if re.search(r"(?i)password\s*=\s*\S+", text):
        val = re.search(r"(?i)password\s*=\s*(\S+)", text)
        if val and not any(w in val.group(1).lower() for w in weak):
            warn(".env has a non-placeholder password — do not commit this file")


def scan_source_secrets() -> None:
    skip_dirs = {".venv", "venv", "build", "__pycache__", ".git", ".pytest_cache", "uploads", "invoices", "docs"}
    skip_files = {"docker-compose.yml"}
    for path in ROOT.rglob("*"):
        try:
            if path.is_dir():
                continue
        except OSError:
            continue
        if any(part in skip_dirs for part in path.parts):
            continue
        if path.suffix not in {".py", ".ts", ".js", ".json", ".yml", ".yaml", ".sh", ".ps1", ".md"}:
            continue
        if path.name in ALLOWED_EXAMPLE or path.name in skip_files:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if "dev-only" in line or "change-me" in line or "CHANGE_ME" in line:
                continue
            if "PASSWORD" in line and ("USER:PASSWORD" in line or "${POSTGRES_PASSWORD}" in line):
                continue
            if "postgresql+psycopg://" in line and ("user:pass" in line or "USER:PASSWORD" in line):
                continue
            for pat in SECRET_PATTERNS:
                if pat.search(line):
                    rel = path.relative_to(ROOT)
                    warn(f"Possible secret pattern in {rel}:{i}")


def check_readme() -> None:
    if not (ROOT / "README.md").is_file():
        fail("README.md missing")


def check_github_files() -> None:
    for name in ("LICENSE", "SECURITY.md", "CONTRIBUTING.md", ".gitleaks.toml"):
        if not (ROOT / name).is_file():
            fail(f"Missing {name}")
    if not (ROOT / "assets" / "chawa_smati_logo.png").is_file():
        fail("Missing assets/chawa_smati_logo.png — run scripts/generate_logo_asset.py")
    if not (ROOT / "docs" / "DEPLOYMENT.md").is_file():
        fail("Missing docs/DEPLOYMENT.md")


def main() -> int:
    os.chdir(ROOT)
    check_readme()
    check_github_files()
    check_env_example_tracked_pattern()
    check_no_real_env_committed()
    check_never_commit_paths()
    scan_source_secrets()

    print("GitHub preflight\n")
    for w in WARNINGS:
        print(f"  WARN  {w}")
    for f in FAILURES:
        print(f"  FAIL  {f}")
    if not FAILURES and not WARNINGS:
        print("  OK    Repository is safe to push (sensitive local files are gitignored).")
    print(f"\n{len(FAILURES)} failures, {len(WARNINGS)} warnings")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
