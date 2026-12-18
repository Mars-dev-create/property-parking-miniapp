#!/usr/bin/env python3
"""Project-local entry point for planning-with-files session catchup.

The implementation remains owned by the locally installed planning-with-files
skill. This wrapper keeps repository instructions independent of a developer's
home directory and works on Windows, macOS, and Linux.
"""

from __future__ import annotations

import os
from pathlib import Path
import runpy
import sys
from typing import Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_NAME = "session-catchup.py"


def _path_from_env(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _candidate_scripts() -> Iterable[Path]:
    """Yield locally available skill scripts in portable preference order."""
    explicit_dir = os.environ.get("PWF_SCRIPT_DIR")
    if explicit_dir:
        yield _path_from_env(explicit_dir) / SCRIPT_NAME

    skill_dir = os.environ.get("CLAUDE_SKILL_DIR")
    if skill_dir:
        yield _path_from_env(skill_dir) / "scripts" / SCRIPT_NAME

    # Allow a future repository-vendored skill without changing the entry point.
    yield PROJECT_ROOT / ".codex" / "skills" / "planning-with-files" / "scripts" / SCRIPT_NAME

    user_dir = Path.home()
    yield user_dir / ".codex" / "skills" / "planning-with-files" / "scripts" / SCRIPT_NAME
    yield user_dir / ".claude" / "skills" / "planning-with-files" / "scripts" / SCRIPT_NAME
    yield (
        user_dir
        / ".claude"
        / "plugins"
        / "marketplaces"
        / "planning-with-files"
        / "scripts"
        / SCRIPT_NAME
    )


def _find_script() -> Path | None:
    current = Path(__file__).resolve()
    seen: set[Path] = set()
    for candidate in _candidate_scripts():
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved in seen or resolved == current:
            continue
        seen.add(resolved)
        if resolved.is_file():
            return resolved
    return None


def main() -> int:
    target = _find_script()
    if target is None:
        print(
            "[planning-with-files] session-catchup.py not found. "
            "Install the planning-with-files skill or set PWF_SCRIPT_DIR "
            "to its scripts directory.",
            file=sys.stderr,
        )
        # Catchup is advisory; a missing local skill must not block the task.
        return 0

    sys.argv = [str(target), *sys.argv[1:]]
    runpy.run_path(str(target), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
