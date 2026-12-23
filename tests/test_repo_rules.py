"""Intent (every rule of the repository is enforced): the repository check rejects what its table says
it rejects."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_repo import file_problems, main, table_problems


@pytest.mark.parametrize(
    "name, lines, message",
    [
        ("src/cutsheet/long.py", 251, "over the limit"),
        ("loose.py", 1, "Python lives in"),
        ("certs/AuthKey_1.p8", 1, "secret files"),
        (".env.local", 1, "secret files"),
        ("package-lock.json", 1, "only lock file"),
    ],
)
def test_a_file_that_breaks_a_rule_is_named(tmp_path, name, lines, message):
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_text("x = 1\n" * lines)

    problems = file_problems(tmp_path, [name])

    assert len(problems) == 1 and name in problems[0] and message in problems[0]


@pytest.mark.parametrize(
    "row, message",
    [
        ("| A rule | convention | `AGENTS.md` |", "no enforcing kind"),
        ("| A rule | test | `gone.py` |", "not exist"),
    ],
)
def test_a_table_row_without_a_real_enforcer_is_named(tmp_path, row, message):
    (tmp_path / "AGENTS.md").write_text("See ENFORCEMENT.md.\n")
    (tmp_path / "ENFORCEMENT.md").write_text(f"| Rule | Kind | Enforcer |\n|---|---|---|\n{row}\n")

    problems = table_problems(tmp_path)

    assert len(problems) == 1 and message in problems[0]


@pytest.mark.parametrize("subject, code", [("fix(reader): keep the sign", 0), ("fixed the sign", 1)])
def test_only_conventional_commit_subjects_pass(tmp_path, subject, code):
    (tmp_path / "message").write_text(subject + "\n")

    assert main(["--message", str(tmp_path / "message")]) == code


@pytest.mark.parametrize(
    "ref, code", [("refs/heads/main", 1), ("refs/heads/topic", 0)], ids=["main", "branch"]
)
def test_only_a_push_to_main_is_refused(ref, code):
    hook = Path(__file__).resolve().parent.parent / ".githooks" / "pre-push"

    done = subprocess.run([str(hook)], input=f"{ref} {'1' * 40} {ref} {'2' * 40}\n", text=True, check=False)

    assert done.returncode == code
