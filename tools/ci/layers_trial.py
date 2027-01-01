#!/usr/bin/env python3
"""Linux trial only. Same compiler, VM and warm Bazel server throughout each comparison."""

import gzip
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import ledger
import receipts
import tests
import verdict_modules

BASE = "b43d0d8abcbf267f1c6dc982610167983e38d9e2"
OUT = Path("trial-data")
OUT.mkdir(exist_ok=True)
order = ["old", "new", "new", "old"]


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
            results.append((event["id"]["testResult"].get("shard", 1), int(result["testAttemptDurationMillis"]), logs[0]))
    assert sorted(i for i, _, _ in results) == list(range(1, expect + 1))
    lines = [line for _, _, log in sorted(results) for line in log]
    (OUT / f"{name}.log").write_text("\n".join(lines) + "\n")
    with gzip.open(OUT / f"{name}.json.gz") as meter_file:
        cpu = json.load(meter_file)["busy"]
    print(name, "elapsed", round(elapsed, 1), "busy", cpu, "shards (ms)", [(i, ms) for i, ms, _ in sorted(results)], flush=True)
    return lines


def variants():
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
    path = "rattle/tests/programs/variants.sh"
    pairs = []
    for i, which in enumerate(order):
        subprocess.run(["git", "restore", "--source", BASE if which == "old" else "HEAD", "--", path], check=True)
        lines = check(f"edits-{i}-{which}", tests.VARIANTS, 4, "--test_env=VARIANTS=cells sending guard")
        cases = sorted(line for line in lines if " fails:  " in line or " proves: " in line)
        for fault in ("an Rc that is Send", "a Cell that is Sync", "sending an Arc", "a guard's drop that keeps the lock"):
            assert sum(fault in line and " fails:  " in line for line in cases) == 1, fault
        pairs.append(cases)
    assert pairs[0] and all(p == pairs[0] for p in pairs)
    subprocess.run(["git", "restore", "--source", "HEAD", "--", path], check=True)


def statements():
    folder = "compiler/proving/statements/tests/check"
    label = f"//{folder}:cases_test"
    # Count the new preparation separately. Both controls and warmed shards compare all prepared files.
    subprocess.run(
        ["bazelisk", "build", "--norun_validations", "--define=checked=off", f"//{folder}:check", "//bazel:checked_linux_logic"],
        cwd="rattle",
        check=True,
    )
    meter = ledger.begin("case-core")
    try:
        subprocess.run(
            ["bazelisk", "build", "--norun_validations", "--define=checked=off", f"//{folder}:case_core"], cwd="rattle", check=True
        )
    finally:
        meter.finish(OUT / "case-core.json.gz")
    pairs = []
    for i, which in enumerate(order):
        cold = "yes" if which == "old" else "no"
        lines = check(f"statements-{i}-{which}", label, 3, f"--test_env=COLD_CASES={cold}")
        pairs.append(sorted(text for text in lines if "every case passes" in text or "counted from 0" in text))
        assert sum("statement core agrees" in line for line in lines) == 3
    assert sum("counted from 0" in line for line in pairs[0]) == 3 and all(p == pairs[0] for p in pairs)
    # Replace a refusal fixture by an accepted crate. Both the old and new checker must still object,
    # for its own exact reason. Only the affected shard needs to run to see each planted fault.
    runfiles = Path("rattle/bazel-bin", folder, "cases_test.sh.runfiles/_main").resolve()
    for fault, shard, error in (("families", 2, "impl-Holds-for-HoldsRefs"), ("operators", 0, "by_symbol")):
        for cold in ("yes", "no"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "cases"
                src = runfiles / "compiler/proving/statements/tests/cases"
                path.mkdir()
                for child in src.iterdir():
                    (path / child.name).symlink_to(src / "boxes" if child.name == fault else child)
                env = os.environ | {
                    "TEST_TMPDIR": tmp,
                    "TEST_SHARD_INDEX": str(shard),
                    "TEST_TOTAL_SHARDS": "3",
                    "COLD_CASES": cold,
                }
                p = subprocess.run(
                    [f"{folder}/cases_test.sh", "--", "--test", "library/core", path],
                    cwd=runfiles,
                    env=env,
                    capture_output=True,
                    text=True,
                )
                print("planted", fault, "cold", cold, p.returncode, p.stdout[-800:], p.stderr[-800:])
                assert p.returncode and f"{fault}: expected {error}" in p.stdout


def maker(source, name, run):
    # Two isolated output bases, no disk cache or run-steps. Emit exactly the normal share receipts.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        begun = root / receipts.BEGUN
        begun.mkdir(parents=True)
        bazel = ["bazelisk", f"--output_base={root / 'base'}"]
        try:
            subprocess.run(
                [
                    *bazel,
                    "build",
                    "--norun_validations",
                    "--disk_cache=",
                    "--remote_cache=",
                    "--define=checked=run",
                    "--define=shared=//library/core:core,//library/std:std",
                    f"--define=begun={begun}",
                    f"--sandbox_writable_path={begun}",
                    "--output_groups=crate_theorem",
                    "//library/core:core",
                    "//library/std:std",
                ],
                cwd="rattle",
                check=True,
            )
            steps, errors = receipts.read(root)
            assert not errors, errors
            meter = ledger.begin(name)
            try:
                verdict_modules.make(tests.RATTLE, steps, source / name, run, name, primary=name == "primary")
            finally:
                meter.finish(OUT / f"{name}.json.gz")
            data = (source / name / "manifest.json").read_text()
            (OUT / f"{name}.json").write_text(data)
            assert set(json.loads(data)["files"]) == set(verdict_modules.STEPS), data
        finally:
            subprocess.run([*bazel, "shutdown"], cwd="rattle", check=True)


def modules():
    run = [os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]]
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp)
        for who in ("primary", "other"):
            maker(source, who, run)
        for label, name, count in ((tests.COMMAND, "command", 27), (tests.PROGRAMS, "programs", 4)):
            pairs = []
            for i, which in enumerate(order):
                if which == "new":
                    os.environ["VERDICT_TEST_MODULES"] = tmp
                else:
                    os.environ.pop("VERDICT_TEST_MODULES", None)
                trial = f"{name}-{i}-{which}"
                lines = check(trial, label, 3)
                pairs.append(sorted(line for line in lines if line.startswith(("== no verdict:", "== a verdict for "))))
                if which == "new":
                    used = OUT / f"{trial}.archives"
                    (OUT / "used").rename(used)
                    taken = {line.split(".record/")[0] for line in used.read_text().splitlines() if line.endswith(".taken")}
                    print("actually took", trial, sorted(taken))
                    need = {
                        step.removeprefix("library/") for step in verdict_modules.STEPS if name == "programs" or "/core/" in step
                    }
                    assert taken >= need, (need, used.read_text())
            assert len(pairs[0]) == count and all(p == pairs[0] for p in pairs), pairs


if __name__ == "__main__":
    {"variants": variants, "modules": modules, "cases": statements}[os.environ["TRIAL"]]()
