"""A first look at the app's own code before it is sent for review. ``python flywheel.py check`` runs the backend tests
and reads the code this app added to the starter against the house rules in ``house_rules.toml``, the way the reviewer
does. See PRE_REVIEW.md."""

import fnmatch
import os
import pathlib
import re
import subprocess
import sys
import tomllib

from flywheel import BACKEND, TOP, tool

SKIP = {".git", ".venv", "node_modules", "dist", "data", "__pycache__", ".pytest_cache", ".idea", ".claude", "samples"}  # as the reviewer
CODE = {".py", ".js", ".jsx", ".ts", ".tsx"}


def check() -> None:
    tests = subprocess.run([tool("poetry"), "run", "pytest", "-q"], cwd=BACKEND, env={**os.environ, "APP_ENV": "test"}, capture_output=True)
    print("The checks of the app pass." if tests.returncode == 0 else "The checks of the app do not pass: `python flywheel.py test` shows which.")
    changed = subprocess.run(["git", "diff", "--name-only", "main"], cwd=TOP, capture_output=True, text=True)
    if changed.returncode:
        sys.exit("Stopped: this folder has no branch main to compare the app's own code with.")
    new = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=TOP, capture_output=True, text=True)
    rules = tomllib.loads((TOP / "house_rules.toml").read_text(encoding="utf-8")).get("rule", [])
    found = 0
    for name in sorted(set(changed.stdout.splitlines() + new.stdout.splitlines())):
        path = TOP / name
        if path.suffix not in CODE or name.startswith("backend/tests/") or SKIP & set(pathlib.PurePosixPath(name).parts) or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for rule in rules:
            if any(fnmatch.fnmatch(name, pattern) for pattern in rule.get("files", ["*"])):
                for number, line in enumerate(text.splitlines(), 1):
                    if re.search(rule["look_for"], line):
                        found += 1
                        print(f"{name}:{number}  {rule['name']} ({rule.get('effect', 'remark')})")
    print(f"House rules: {found} finding{'' if found == 1 else 's'} in the app's own code.")
