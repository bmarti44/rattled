#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Throwaway. On ARM64: has Bazel build and run the tests with build/rattle, which runs there and writes for ARM64.

    native.py list FILE           writes every test rule under //tests, with those marked manual
    native.py test PART TARGET..  runs those tests of a part like 2/4, without their proofs
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rattle/targets/aarch64-linux/tests"))
from compile import RATTLE, rules

TARGET = "--define=target=aarch64-linux"
PROOFS = ("_theorem_test", "_verdict_test", "logic_test", "_checked_test", "_proves_test", "proves_test", "_logic_test")


def change(file, *pairs):
    path = RATTLE / file
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) >= 1, old
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


def without_proofs():
    """A build without a verdict where there would be one, with a second try, and C as ARM64 has it."""
    change(
        "bazel/rules.bzl",
        ("    if ctx.attr.proved:\n        checks = ctx.attr.with_tests", "    if False:\n        checks = ctx.attr.with_tests"),
        ('words.append("--no-fallback")', "pass"),
    )
    change("tests/defs.bzl", ('if kwargs.get("proved", True) else said', "if False else said"))
    for file in (RATTLE / "tests").rglob("BUILD.bazel"):
        text = file.read_text(encoding="utf-8")
        new = re.sub(r'"-mcmodel=[a-z]+",? ?', "", text)
        if new != text:
            file.write_text(new, encoding="utf-8")


def found():
    return rules('kind("_test rule$", //tests/...)')


def test(part, *targets):
    without_proofs()
    number, parts = map(int, part.split("/"))
    patterns = [it.removesuffix("...") for it in targets]
    names = sorted(
        name for name, it in found().items()
        if it["kind"] not in PROOFS and any(name.startswith(p) for p in patterns)
    )
    names = names[len(names) * (number - 1) // parts : len(names) * number // parts]
    print(len(names), "tests", flush=True)
    Path("names").write_text("\n".join(names), encoding="utf-8")
    done = subprocess.run(
        ["bazelisk", "test", "--noshow_progress", "--keep_going", "--norun_validations", "--test_output=errors", TARGET,
         "--build_event_json_file=events.json", f"--target_pattern_file={Path('names').resolve()}"], cwd=RATTLE,
    )
    results = {}
    for line in (RATTLE / "events.json").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if "testSummary" in event:
            results[event["id"]["testSummary"]["label"].removeprefix("@@")] = event["testSummary"]["overallStatus"]
    results = {name: results.get(name, "NOT BUILT") for name in names}
    Path("results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    for status in sorted(set(results.values())):
        of = [name for name in names if results[name] == status]
        print(len(of), status, *([] if status == "PASSED" else of), sep="\n  ")
    sys.exit(done.returncode)


if sys.argv[1] == "list":
    Path(sys.argv[2]).write_text(json.dumps(found(), indent=1), encoding="utf-8")
else:
    test(*sys.argv[2:])
