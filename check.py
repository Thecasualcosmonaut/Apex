"""Run Apex scripts in isolated interpreters. Default to all tests."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parent
UI = {"test302ui.py", "test304.py", "test306ui.py"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", nargs="?", default="all",
                        help="all, core, ui, or one test filename")
    scope = parser.parse_args().scope
    tests = sorted(p.name for p in ROOT.glob("test*.py") if p.is_file())
    if not tests or UI.difference(tests):
        parser.error("Incomplete Apex checkout")
    if scope == "core":
        tests = [name for name in tests if name not in UI]
    elif scope == "ui":
        tests = sorted(UI)
    elif scope in tests:
        tests = [scope]
    elif scope != "all":
        parser.error("Unknown scope or test script")

    # Script assertions are part of the suite, including in optimized shells.
    env = os.environ.copy()
    env.pop("PYTHONOPTIMIZE", None)
    start = perf_counter()
    failed = []
    for name in tests:
        before = perf_counter()
        result = subprocess.run([sys.executable, name], cwd=ROOT, env=env)
        if result.returncode:
            failed.append(name)
        print(f"{name} {'FAIL' if result.returncode else 'PASS'} "
              f"{perf_counter()-before:.3f}s", flush=True)
    print(f"{scope} {len(tests)-len(failed)}/{len(tests)} passed "
          f"in {perf_counter()-start:.3f}s")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
