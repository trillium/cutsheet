# cutsheet

Calibration sheets for print-and-cut work, and a photo reader that turns photos of them into a profile.

- One check command: `make check` (format, lint, types, repository rules, secret scan, tests). It needs
  `uv` and `gitleaks`, and CI runs the same command.
- Hooks: `git config core.hooksPath .githooks` once per clone.
- Layout: the package is in `src/cutsheet/`, tests in `tests/`, repository scripts in `scripts/`.
- Rules and what enforces each are in [ENFORCEMENT.md](ENFORCEMENT.md). A new rule comes with its enforcer
  in the same change.
- Accuracy claims come from a run. All testing so far uses simulated photos (`tests/photo_sim.py`), and the
  README says so until a real print has been read.
