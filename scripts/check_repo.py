"""Repository rules no linter covers: file length, folder layout, forbidden files, the enforcement table.

Run with no argument for the tracked and staged files, or `--message FILE` to check a commit subject.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 250
CODE_HOMES = ("src/cutsheet/", "tests/", "scripts/")
FORBIDDEN = re.compile(
    r"(\.(p8|p12|pfx|mobileprovision|provisionprofile|pem|key|keychain)$)|(^|/)(AuthKey_[^/]*|\.env[^/]*)$"
)
FOREIGN_LOCKS = {"poetry.lock", "Pipfile.lock", "pdm.lock", "package-lock.json", "yarn.lock", "bun.lock"}
SUBJECT = re.compile(r"^(feat|fix|chore|test|refactor|docs|perf)(\([a-z0-9-]+\))?!?: \S")
KINDS = {"structure", "lint", "hook", "ci", "test"}


def listed_files(root: Path) -> list[str]:
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard"]
    done = subprocess.run(command, cwd=root, capture_output=True, text=True, check=True)
    return [name for name in done.stdout.splitlines() if (root / name).is_file()]


def file_problems(root: Path, files: list[str]) -> list[str]:
    problems = []
    for name in files:
        if FORBIDDEN.search(name):
            problems.append(f"{name}: signing and secret files are not committed")
        if Path(name).name in FOREIGN_LOCKS:
            problems.append(f"{name}: uv.lock is the only lock file")
        if not name.endswith(".py"):
            continue
        if not name.startswith(CODE_HOMES):
            problems.append(f"{name}: Python lives in {', '.join(CODE_HOMES)}")
        lines = len((root / name).read_text().splitlines())
        if lines > MAX_LINES:
            problems.append(f"{name}: {lines} lines, over the limit of {MAX_LINES}; split it")
    return problems


def table_problems(root: Path) -> list[str]:
    """Every row of ENFORCEMENT.md names a known kind and enforcer files that exist."""
    problems = []
    rows = 0
    rules = (root / "ENFORCEMENT.md").read_text().split("\n## ")[0]  # later sections are prose tables
    for line in rules.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 3 or cells[0] == "Rule" or set(cells[0]) <= {"-"}:
            continue
        rows += 1
        rule, kind, enforcers = cells
        if kind not in KINDS:
            problems.append(f"ENFORCEMENT.md: {rule!r} has no enforcing kind ({kind})")
        named = re.findall(r"`([^`]+)`", enforcers)
        if not named:
            problems.append(f"ENFORCEMENT.md: {rule!r} names no enforcer")
        problems += [f"ENFORCEMENT.md: {path} does not exist" for path in named if not (root / path).exists()]
    if not rows:
        problems.append("ENFORCEMENT.md: no rules found")
    if "ENFORCEMENT.md" not in (root / "AGENTS.md").read_text():
        problems.append("AGENTS.md does not point at ENFORCEMENT.md")
    return problems


def main(argv: list[str]) -> int:
    if argv[:1] == ["--message"]:
        subject = Path(argv[1]).read_text().splitlines()[0]
        if SUBJECT.match(subject) or subject.startswith(("Merge ", "Revert ")):
            return 0
        print(f"commit subject is not a conventional commit: {subject}", file=sys.stderr)
        return 1
    problems = file_problems(ROOT, listed_files(ROOT)) + table_problems(ROOT)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
