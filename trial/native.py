#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Throwaway. On ARM64: has Bazel build and run the tests with build/rattle, which runs there and writes for ARM64.

    native.py list FILE           writes every test rule under //tests, with those marked manual
    native.py programs 2/4        runs the second quarter of the tests of programs and messages, without their proofs
    native.py large 1/1           runs those that need much memory or disk
    native.py scripts 1/2         runs those whose script calls the compiler, most of them for its prover
    native.py proofs 1/1          runs those of a theorem
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rattle/targets/aarch64-linux/tests"))
from compile import RATTLE, rules

EVENTS = Path("events.json").resolve()
TARGET = "--define=target=aarch64-linux"
# These need a theorem or the prover's own libraries, and no program of theirs runs.
PROOFS = ("_theorem_test", "_checked_test", "_proves_test")
# Each takes an hour or more, or a second checkout.
LONG = ("//tests/programs:variants_test", "//tests/verdict:command_test", "//tests/verdict:other_module_test")
# Both hold 4 GiB or more in memory or on disk.
LARGE = re.compile("4_gib|//tests/config:large_|//tests/ffi/large")


# What failed in run 52008487976 and shouldn't.
SOME = {
    "some-scripts": [f"//tests/unproved:{name}_test" for name in (
        "by_item", "checks", "incremental", "incremental.baseline", "permission", "refusals", "sessions", "sessions.baseline",
    )] + ["//tests/config:limits_test", "//tests/config:limits_run_test"],
    "some-programs": [f"//tests/running_out:{name}{level}_test" for name in ("conditional", "conditional_type", "proved")
                      for level in ("", ".baseline", ".o3", ".o3_crates")]
    + [f"//tests/ffi/empty_arrays:{name}{level}_test" for name in ("main", "nested", "other", "same") for level in ("", ".baseline")],
}
# The link for ARM64 has to refuse these.
REFUSED = "//tests/ffi/empty_arrays:"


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
    change(
        "tests/defs.bzl",
        # A conditional verdict stays one. What else would have one says more than nothing here, and not always the same.
        ('"//tests:silent.txt" if kwargs.get("proved", True)', '("//tests:silent.txt" if kwargs.get("axioms") else None) if kwargs.get("proved", True)'),
    )
    for file in (RATTLE / "tests").rglob("BUILD.bazel"):
        text = file.read_text(encoding="utf-8")
        new = re.sub(r'"-mcmodel=[a-z]+",? ?', "", text)
        if new != text:
            file.write_text(new, encoding="utf-8")


def found():
    return rules('kind("_test rule$", //tests/...)')


def group(name, it):
    if "needs_processor" in (it["tags"] or []):
        return "x86-64"
    if name in LONG:
        return "long"
    if it["kind"] in PROOFS:
        return "proofs"
    if it["kind"] == "logic_test":
        return "scripts"
    if not LARGE.search(name):
        return "programs"
    return next((group for group in ("4_gib", "large_code", "large_data") if group in name), "large")


def test(wanted, part):
    if wanted not in ("scripts", "proofs", "some-scripts"):
        without_proofs()
    validations = [] if wanted == "proofs" else ["--norun_validations"]
    if wanted.startswith(("large", "4_gib")):
        validations.append("--local_test_jobs=1")
    number, parts = map(int, part.split("/"))
    names = sorted(name for name, it in found().items() if group(name, it) == wanted or name in SOME.get(wanted, ()))
    names = names[len(names) * (number - 1) // parts : len(names) * number // parts]
    print(len(names), "tests", flush=True)
    Path("names").write_text("\n".join(names), encoding="utf-8")
    done = subprocess.run(
        ["bazelisk", "test", "--noshow_progress", "--keep_going", *validations, "--test_output=errors", TARGET,
         f"--build_event_json_file={EVENTS}", f"--target_pattern_file={Path('names').resolve()}"], cwd=RATTLE,
    )
    results = {}
    for line in EVENTS.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if "testSummary" in event:
            results[event["id"]["testSummary"]["label"].removeprefix("@@")] = event["testSummary"]["overallStatus"]
    results = {name: results.get(name, "NOT BUILT") for name in names}
    for name in names:
        if name.startswith(REFUSED):
            results[name] = "REFUSED, as it has to be" if results[name] == "NOT BUILT" else "NOT REFUSED"
    Path("results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    for status in sorted(set(results.values())):
        of = [name for name in names if results[name] == status]
        print(len(of), status, *([] if status == "PASSED" else of), sep="\n  ")
    sys.exit(done.returncode)


if sys.argv[1] == "list":
    Path(sys.argv[2]).write_text(json.dumps(found(), indent=1), encoding="utf-8")
else:
    test(*sys.argv[1:])
