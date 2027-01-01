#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Linux trial only. Same compiler, VM and warm Bazel server throughout each comparison."""

import collections
import gzip
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import ledger
import tests

BASE = "51d203163d8ddfee8e1acf7bab4550d4b9fff04a"
OUT = Path("trial-data")
OUT.mkdir(exist_ok=True)
order = ["old", "new", "new", "old"]
changed = [
    "rattle/tests/programs/variants.sh",
    "rattle/tests/programs/assuming/variants.sh",
    "rattle/tests/programs/BUILD.bazel",
    *(
        f"rattle/tests/verdict/{file}"
        for file in (
            "command.sh",
            "programs.sh",
            "first_program.sh",
            "common.sh",
            "BUILD.bazel",
        )
    ),
]


def scripts(which):
    # Only the top-level test scripts and their BUILD files change. Each nested clone has the very same committed sources.
    source = BASE if which == "old" else "HEAD"
    subprocess.run(["git", "restore", "--source", source, "--", *changed], check=True)


def check(name, label, expect, *options):
    print("==", name, flush=True)
    meter = ledger.begin(name)
    assert meter
    start = time.monotonic()
    try:
        subprocess.run(
            [
                "tools/ci/tests.py",
                "1",
                "1",
                "--define=checked=off",
                "--norun_validations",
                "--nocache_test_results",
                *options,
                label,
            ],
            check=True,
        )
    finally:
        meter.finish(OUT / f"{name}.json.gz")
    elapsed = time.monotonic() - start
    results = []
    for event in tests.all_events(Path("events.json")):
        if event.get("id", {}).get("testResult", {}).get("label") == label:
            result = event["testResult"]
            assert result["status"] == "PASSED" and not result.get("cachedLocally"), result["status"]
            logs = [tests.lines_of(file) for file in result["testActionOutput"] if file["name"] == "test.log"]
            assert len(logs) == 1 and logs[0]
            results.append(
                (
                    event["id"]["testResult"].get("shard", 1),
                    int(result.get("testAttemptDurationMillis", 0)),
                    logs[0],
                )
            )
    print("found shards", [(i, ms, len(log)) for i, ms, log in results])
    assert sorted(i for i, _, _ in results) == list(range(1, expect + 1))
    lines = [line for _, _, log in sorted(results) for line in log]
    (OUT / f"{name}.log").write_text("\n".join(lines) + "\n")
    with gzip.open(OUT / f"{name}.json.gz") as file:
        cpu = json.load(file)["busy"]
    print(
        name,
        "elapsed",
        round(elapsed, 1),
        "busy",
        cpu,
        "shards (ms)",
        [(i, ms) for i, ms, _ in sorted(results)],
        flush=True,
    )
    return lines


def cases(lines):
    return sorted(line for line in lines if " fails:  " in line or " proves: " in line)


def variants():
    # Warm the inputs of both versions before measuring. No test has run yet.
    subprocess.run(
        [
            "bazelisk",
            "build",
            "--norun_validations",
            "--define=checked=off",
            "//tests/made:standard",
            "//bazel:checked_linux_logic",
        ],
        cwd="rattle",
        check=True,
    )
    pairs = []
    for i, which in enumerate(order):
        scripts(which)
        pairs.append(
            cases(
                check(
                    f"clients-{i}-{which}",
                    tests.VARIANTS,
                    1 if which == "old" else 4,
                    "--test_env=VARIANTS=assuming boxes",
                )
            )
        )
    assert pairs[0] and all(p == pairs[0] for p in pairs)
    scripts("new")
    all_lines = []
    for share in range(1, 5):
        all_lines += check(f"share-{share}", tests.VARIANTS, 4, f"--test_env=VARIANTS={share}/4")
    programs = collections.Counter(line.split("\t")[2] for line in all_lines if line.startswith("variants-time-v1\tprogram\t"))
    steps = sum(line.startswith("variants-time-v1\tstep\t") for line in all_lines)
    said = cases(all_lines)
    digest = hashlib.sha256(("\n".join(said) + "\n").encode()).hexdigest()
    print(
        "programs, steps, case lines and SHA-256",
        len(programs),
        steps,
        len(said),
        digest,
        flush=True,
    )
    assert len(programs) == 75 and set(programs.values()) == {1}
    assert steps == 2235 - 245 and len(said) == 845
    # Sorted stdout of the same cases in run 53146121848.
    assert digest == "e2861b9ea84d755f00e72469ba03a2fa90271a562d317575e6f67bb871506795"


def verdicts():
    # The only comparison of times is command against itself. Each invocation gets a new private cache.
    def calls(lines):
        return sorted(line for line in lines if line.startswith(("== no verdict:", "== a verdict for ")))

    runs = []
    for i, which in enumerate(order):
        scripts(which)
        runs.append(calls(check(f"command-{i}-{which}", tests.COMMAND, 1 if which == "old" else 3)))
    assert len(runs[0]) == 27 and all(r == runs[0] for r in runs), runs
    print("same verdict cases", len(runs[0]), flush=True)
    scripts("new")
    assert len(calls(check("programs", tests.PROGRAMS, 3))) == 4
    assert len(calls(check("first", tests.FIRST_PROGRAM, 2))) == 2


if __name__ == "__main__":
    try:
        {"variants": variants, "verdicts": verdicts}[os.environ["TRIAL"]]()
    finally:
        scripts("new")
