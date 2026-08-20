"""Frozen-build entry point.

PyInstaller runs the entry script as ``__main__`` with no package context,
so ``bodydash/app/main.py`` (which uses relative imports) cannot be
the entry point directly.  This tiny launcher imports it absolutely.
"""

import multiprocessing
import sys


def run() -> int:
    from bodydash.app.main import main

    return main()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(run())
