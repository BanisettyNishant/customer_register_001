"""The commands of this app: setup, run, test, document, check, answers. Needs only Python. Run from the top folder.

    python flywheel.py setup [name] [user]   first-time setup. Safe to run again: it skips what exists and deletes nothing.
    python flywheel.py run            start the backend and the frontend
    python flywheel.py test           run the backend tests
    python flywheel.py document       run every check, take the pictures and write the test document (test_report/)
    python flywheel.py check          a first look before the review: the tests, and the app's own code against the house rules
    python flywheel.py answers        the fix list of the latest review and the approvers' replies that count
    python flywheel.py password       the first password was lost: make a new one for the first user, shown once
"""

import base64
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

TOP = pathlib.Path(__file__).parent.resolve()
BACKEND, FRONTEND = TOP / "backend", TOP / "frontend"
PROJECT, ENV = TOP / "project.json", TOP / ".env"


def tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        sys.exit(f"'{name}' is not installed on this machine. Install it and run the command again.")
    return found


def call(folder: pathlib.Path, *command: str, **env: str) -> None:
    done = subprocess.run([tool(command[0]), *command[1:]], cwd=folder, env={**os.environ, **env})
    if done.returncode:
        sys.exit(f"Stopped: '{' '.join(command)}' failed in {folder.name}/.")


def setup(name: str | None, user: str | None) -> None:
    # 1 and 2. The name and the first user are asked once and recorded. Everything else is named from the name.
    if PROJECT.exists():
        name = json.loads(PROJECT.read_text())["name"]
    else:
        name = (name or input("What is the name of the solution? ")).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,29}", name):
            sys.exit("The name must start with a letter and use only small letters, digits and underscores (2 to 30).")
        user = (user or input("What is your user name for the first login? ")).strip().lower()
        if not user:
            sys.exit("The first user needs a name.")
        PROJECT.write_text(json.dumps({"name": name, "first_user": user}, indent=2) + "\n")
    # 3. Settings. Without a .env the app runs on this one machine, with keys made here.
    if not ENV.exists():
        shutil.copyfile(TOP / ".env.example", ENV)
    for key in ("ENCRYPTION_KEY", "LOGIN_SECRET_KEY"):
        if re.search(rf"^{key}=\s*$", ENV.read_text(), re.MULTILINE):
            made = base64.b64encode(os.urandom(32)).decode()
            ENV.write_text(re.sub(rf"^{key}=\s*$", f"{key}={made}", ENV.read_text(), flags=re.MULTILINE))
    # 4. Packages. Core comes from the file in vendor/.
    call(BACKEND, "poetry", "install", "--no-interaction")
    call(FRONTEND, "npm", "install", "--no-audit", "--no-fund")
    # The Excel reader of DuckDB. Core never fetches it while the app runs, so setup does, once for this machine. It needs the internet.
    fetched = subprocess.run([tool("poetry"), "run", "python", "-c", "import duckdb; duckdb.connect().execute('INSTALL excel')"], cwd=BACKEND, capture_output=True)
    if fetched.returncode:
        print("Excel files cannot be read yet: the DuckDB add-on 'excel' could not be fetched. Run setup again when the internet is reachable.")
    # 5 to 9. Database, core's tables, the app's tables, storage, the first user, report.
    call(BACKEND, "poetry", "run", "python", "-m", "app.prepare")


def start(**env: str) -> list:
    return [subprocess.Popen([tool("poetry"), "run", "uvicorn", "app.main:app", "--port", "8000"], cwd=BACKEND, env={**os.environ, **env}),
            subprocess.Popen([tool("npm"), "run", "dev"], cwd=FRONTEND)]


def stop(running: list) -> None:
    for process in running:
        if os.name == "nt":  # on Windows npm starts a child that a plain stop would leave running
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        else:
            process.terminate()


def run() -> None:
    running = start()
    print("\nOpen http://localhost:5173 in the browser. Press Ctrl+C here to stop.\n", flush=True)
    try:
        running[0].wait()
    except KeyboardInterrupt:
        pass
    finally:
        stop(running)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "setup":
        setup(*(sys.argv[2:4] + [None, None])[:2])
    elif command == "run":
        run()
    elif command == "test":
        call(BACKEND, "poetry", "run", "pytest", "-q", APP_ENV="test")
    elif command == "document":
        import testdoc
        testdoc.document()
    elif command == "check":
        import check
        check.check()
    elif command == "answers":
        import answers
        answers.main()
    elif command == "password":
        call(BACKEND, "poetry", "run", "python", "-m", "app.prepare", "password")
    else:
        sys.exit(__doc__)
