# Enforcement

Each binding rule and the mechanism that enforces it. `make check` runs every `ci` row.

| Rule | Kind | Enforcer |
|------|------|----------|
| Code is formatted and linted | ci | `Makefile`, `.github/workflows/check.yml` |
| Strict types, no explicit `Any` in the package and scripts | ci | `pyproject.toml`, `.github/workflows/check.yml` |
| No Python file over 250 lines | hook | `scripts/check_repo.py`, `.githooks/pre-commit` |
| Python lives in `src/cutsheet/`, `tests/` or `scripts/` | hook | `scripts/check_repo.py`, `.githooks/pre-commit` |
| No signing or secret files, and no other lock file | hook | `scripts/check_repo.py`, `.githooks/pre-commit` |
| No secrets in history | ci | `Makefile`, `.github/workflows/check.yml` |
| Conventional commit subjects | hook | `.githooks/commit-msg` |
| No direct pushes to `main` | hook | `.githooks/pre-push` |
| Every rule here names an enforcer that exists | ci | `scripts/check_repo.py` |
| The page reads both sides in Chromium and WebKit before it is published | ci | `.github/workflows/page.yml`, `tests/test_page_journey.py` |
| The back is corrected to under 0.002 in at turns of 0, 0.15 and 0.3 degrees | test | `tests/test_turn.py` |

## Canon modules

The repository was set up against the author's Canon project standard, used as a checklist only.

| Module | Status | Why |
|--------|--------|-----|
| agent-guardrails | swapped | `AGENTS.md` and `scripts/check_repo.py` |
| ci | swapped | GitHub Actions running `make check` |
| hooks | swapped | plain `.githooks/` |
| linting | swapped | Ruff and mypy instead of Biome |
| testing | swapped | pytest instead of Vitest, driving Playwright for the page |
| analytics, auth, email, errors, feedtack | not applicable | a command and a static page, with no service |
| content-acceptance, css-normalize, design-system, styling, theming | not applicable | one plain page with one style sheet |
| data-seam, migration-allocator | not applicable | no database |
| no-comments | not applicable | opt-in; comments here record why |
| spellcheck | not applicable | opt-in |
