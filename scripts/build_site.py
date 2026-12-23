"""Build the web page into a folder any static host can serve: web/ plus the package it runs.

uv run python scripts/build_site.py [FOLDER]
"""

from __future__ import annotations

import html
import shutil
import sys
import zipfile
from pathlib import Path

from cutsheet.web import piece_choices

ROOT = Path(__file__).resolve().parent.parent
CHOICES_MARK = "<!-- piece choices -->"


def choices_html() -> str:
    groups = []
    for group, choices in piece_choices().items():
        options = "".join(
            f'<option value="{html.escape(value)}">{html.escape(label)}</option>'
            for value, label in choices.items()
        )
        groups.append(f'<optgroup label="{html.escape(group)}">{options}</optgroup>')
    return "".join(groups)


def build(site: Path) -> None:
    shutil.copytree(ROOT / "web", site, dirs_exist_ok=True)
    page = (site / "index.html").read_text()
    if CHOICES_MARK not in page:
        raise SystemExit(f"web/index.html has no {CHOICES_MARK}")
    (site / "index.html").write_text(page.replace(CHOICES_MARK, choices_html()))
    package = ROOT / "src"
    with zipfile.ZipFile(site / "cutsheet.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((package / "cutsheet").glob("*.py")):
            archive.write(path, path.relative_to(package))


def main(argv: list[str]) -> int:
    site = Path(argv[0]) if argv else ROOT / "_site"
    build(site)
    print(site)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
