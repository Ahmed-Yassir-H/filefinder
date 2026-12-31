"""Runs every check at the same time. Usage: uv run python scripts/check.py"""

import io
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"

Check = tuple[str, list[str], Path]


def python(*args: str) -> list[str]:
    return [sys.executable, "-m", *args]


def program(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise SystemExit(f"{name} was not found. See README.md, then open a new terminal.")
    return path


def npm(script: str) -> list[str]:
    return [program("npm"), "run", script]


# These wait for real events, so they run beside the other tests to save time.
SLOW_TESTS = ("tests/test_watcher.py", "tests/test_api.py")
READER_TESTS = ("tests/test_reader_process.py", "tests/test_ocr.py")

# Needs the built interface.
REAL_APP = "tests/test_real_app.py"
SEPARATE_TESTS = (*SLOW_TESTS, *READER_TESTS, REAL_APP)

CHECKS: list[Check] = [
    ("Package list is current", [program("uv"), "lock", "--check"], ROOT),
    ("Python lint", python("ruff", "check", "."), ROOT),
    ("Python format", python("ruff", "format", "--check", "."), ROOT),
    ("Python types", python("mypy"), ROOT),
    ("Watching and server tests", python("pytest", "-q", *SLOW_TESTS), ROOT),
    ("File reader tests", python("pytest", "-q", *READER_TESTS), ROOT),
    (
        "Other Python tests",
        python(
            "pytest", "-q", *(f"--ignore={path}" for path in (*SLOW_TESTS, *READER_TESTS, REAL_APP))
        ),
        ROOT,
    ),
    ("Interface lint", npm("lint"), FRONTEND),
    ("Interface tests", npm("test"), FRONTEND),
]


def run(check: Check) -> tuple[str, bool, float, str]:
    name, command, folder = check
    start = time.monotonic()
    result = subprocess.run(
        command,
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = result.stdout + result.stderr
    return name, result.returncode == 0, time.monotonic() - start, output


def report(result: tuple[str, bool, float, str]) -> bool:
    name, passed, seconds, output = result
    print(f"{'PASS' if passed else 'FAIL'}  {name} ({seconds:.1f}s)", flush=True)
    if not passed or name.endswith("tests"):
        print(output.strip(), flush=True)
    return passed


def main() -> int:
    # Some Windows consoles cannot show symbols such as a tick, which test tools print.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # Half the processor threads, so the computer stays usable.
    workers = max(2, (os.cpu_count() or 4) // 2)
    with ThreadPoolExecutor(workers) as pool:
        # The end-to-end tests need the built interface, so they run after it.
        build = pool.submit(run, ("Interface types and build", npm("build"), FRONTEND))
        results = [report(result) for result in pool.map(run, CHECKS)]
        results.append(report(build.result()))
    if results[-1]:
        results.append(report(run(("Real app tests", python("pytest", "-q", REAL_APP), ROOT))))
        results.append(report(run(("End-to-end tests", npm("e2e"), FRONTEND))))
    else:
        print("SKIP  Real app and end-to-end tests (the build failed)")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
