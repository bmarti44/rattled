#!/usr/bin/env python3
"""Runs every test of the tools in this folder, in four parts at once."""

import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def names(suite):
    for test in suite:
        yield from names(test) if isinstance(test, unittest.TestSuite) else [test.id()]


def run(part):
    return subprocess.run([sys.executable, "-B", "-m", "unittest", *part], cwd=HERE).returncode


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    tests = sorted(names(unittest.defaultTestLoader.discover(HERE)))
    with ThreadPoolExecutor() as pool:
        failed = any(list(pool.map(run, [tests[start::4] for start in range(4)])))
    print(f"{'FAIL' if failed else 'PASS'} {len(tests)} tests of the tools")
    sys.exit(failed)
