#!/usr/bin/env python3
"""
Terminology lint for user-facing UI strings.

Checks Python string literals in selected files and fails if banned words appear.
This helps keep language consistent (e.g., prefer "workspace" over "business").
"""

from __future__ import annotations

import ast
import re
import sys
import tokenize
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCAN_PATHS = [ROOT / "ui", ROOT / "main.py", ROOT / "legacy" / "ui", ROOT / "legacy" / "main.py"]
BANNED_TERMS = ("business", "organization")
IGNORE_FILES = {
    # Internal IDs/storage names; not user-facing copy.
    str(ROOT / "ui" / "restaurant_view.py"),
}


def iter_python_files() -> list[Path]:
    files: list[Path] = []
    for p in SCAN_PATHS:
        if p.is_file() and p.suffix == ".py":
            files.append(p)
        elif p.is_dir():
            files.extend(p.rglob("*.py"))
    return sorted(files)


def string_value(token_text: str) -> str | None:
    try:
        value = ast.literal_eval(token_text)
    except Exception:
        return None
    return value if isinstance(value, str) else None


def find_violations(path: Path) -> list[tuple[int, str, str]]:
    violations: list[tuple[int, str, str]] = []
    pattern = re.compile(r"\b(" + "|".join(re.escape(t) for t in BANNED_TERMS) + r")\b", re.IGNORECASE)

    with path.open("rb") as f:
        for tok in tokenize.tokenize(f.readline):
            if tok.type != tokenize.STRING:
                continue
            value = string_value(tok.string)
            if not value:
                continue
            # Heuristic: ignore likely internal keys/identifiers.
            v = value.strip()
            if not v:
                continue
            if ("_" in v or "." in v or "/" in v) and " " not in v:
                continue
            if re.fullmatch(r"[a-z0-9_-]+", v):
                continue
            m = pattern.search(value)
            if m:
                snippet = value.strip().replace("\n", " ")
                if len(snippet) > 120:
                    snippet = snippet[:117] + "..."
                violations.append((tok.start[0], m.group(1).lower(), snippet))
    return violations


def main() -> int:
    failures: list[tuple[Path, int, str, str]] = []
    for path in iter_python_files():
        if str(path) in IGNORE_FILES:
            continue
        for line, term, snippet in find_violations(path):
            failures.append((path, line, term, snippet))

    if not failures:
        print("terminology_lint: OK")
        return 0

    print("terminology_lint: FAIL")
    print("Found banned user-facing terms. Prefer 'workspace' wording.\n")
    for path, line, term, snippet in failures:
        rel = path.relative_to(ROOT)
        print(f"- {rel}:{line} | term='{term}' | \"{snippet}\"")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

