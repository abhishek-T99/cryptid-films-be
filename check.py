#!/usr/bin/env python
"""The merge gate. One command, four checks, in order.

    python check.py

Runs exactly what CI runs, so "it passed locally" means something:

  1. manage.py check --deploy       production-readiness warnings
  2. makemigrations --check         a model changed without a migration
  3. manage.py test                 the suite, including the 38-route walk
  4. spectacular --validate         the AUTHORITATIVE schema gate

Step 4 is authoritative; the equivalent unit test is its fast inner loop. Both
run the same command — the test so a developer sees a break in seconds, this
so the merge is blocked.

Exits non-zero on the first failure.
"""

import os
import subprocess
import sys

STEPS = [
    (
        "System checks (deploy)",
        [sys.executable, "manage.py", "check", "--deploy"],
        # DEBUG=False is what --deploy is for; a throwaway key keeps the one
        # expected SECRET_KEY warning from masking a real one.
        {"DJANGO_DEBUG": "False"},
    ),
    (
        "Migrations are in sync",
        [sys.executable, "manage.py", "makemigrations", "--check", "--dry-run"],
        {},
    ),
    ("Test suite", [sys.executable, "manage.py", "test"], {}),
    (
        "OpenAPI schema (authoritative)",
        [
            sys.executable, "manage.py", "spectacular",
            "--validate", "--fail-on-warn", "--file", os.devnull,
        ],
        {},
    ),
]


def main():
    for index, (label, command, extra_env) in enumerate(STEPS, 1):
        print(f"\n[{index}/{len(STEPS)}] {label}", flush=True)
        env = {**os.environ, **extra_env}
        result = subprocess.run(command, env=env)
        if result.returncode != 0:
            print(f"\nFAILED: {label}", file=sys.stderr)
            return result.returncode

    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
