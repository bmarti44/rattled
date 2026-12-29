#!/usr/bin/env python3
"""TRIAL. What one verdict step for a program and its twins could save. It changes no compiler.

    twins.py RELEASE    RELEASE is the folder of an installed release

With less table space than the default, a verdict step prints a note once the program is checked, and only then generates code.
So its processor time splits at its first word: what a second step for the same program repeats, and what it needs of its own. One step for two executables would take
the check once and both code generations. This takes the test programs of one file, in an order that their names' hashes give,
and measures with 4 threads the step as it is, with --baseline, and with the two forms of -O3. Each runs alone, and then as
many at once as there are processors, which is far more than the machine can take. It checks no result but the exit status.
"""

import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RELEASE = Path(sys.argv[1]).resolve()
TESTS = Path(__file__).resolve().parent.parent / "rattle/tests"
REAL = RELEASE / "build/rattle"
WORK = Path("/tmp/twins")
PROGRAMS = int(os.environ.get("PROGRAMS", "24"))
ROUNDS = 3
SAID = {}
TICKS = os.sysconf("SC_CLK_TCK")
FORMS = {
    "program": [],
    "baseline": ["--baseline"],
    "o3": ["-O3", "--whole-program", "--no-fallback"],
    "o3_crates": ["-O3", "--no-fallback"],
}
WRAPPER = f"""#!/bin/bash
if [ "$1" = verdict ]; then printf '%s\\0' "$@" > "$ARGUMENTS/verdict"; cp "${{@: -1}}" "$ARGUMENTS"; fi
exec {REAL} "$@"
"""


def candidates():
    found = []
    for main in TESTS.rglob("src/main.rt"):
        folder = main.parent.parent
        build = folder / "BUILD.bazel"
        alone = len(list(folder.rglob("*.rt"))) == 1 and not (folder / "specs").exists() and not (folder / "proofs").exists()
        text = build.read_text() if build.exists() else ""
        # A program with foreign code or without a proof has no such step, or keeps its own.
        if alone and "program_test(" in text and not re.search(r"cc_deps|rust_deps|proved = |axioms", text):
            found.append(main)
    return sorted(found, key=lambda it: hashlib.sha256(str(it.relative_to(TESTS)).encode()).hexdigest())


def arguments(main, number):
    """The verdict step's arguments as rattle-run gives them, or None if the program needs more than one file."""
    folder = WORK / f"p{number}"
    (folder / "made").mkdir(parents=True)
    source = folder / f"program{number}.rt"
    shutil.copy(main, source)
    done = subprocess.run(
        [WORK / "rattle/rattle-run", "--output", folder / "made/out", source],
        capture_output=True,
        text=True,
        errors="replace",
        stdin=subprocess.DEVNULL,
        env={**os.environ, "ARGUMENTS": str(folder)},
        timeout=600,
    )
    if not (folder / "verdict").exists() or not (folder / f"program{number}.theorem").exists():
        print(f"left out: {main.relative_to(TESTS)}: {done.stderr.strip()[-160:]!r}")
        return None
    return [
        str(folder / f"program{number}.theorem") if it.endswith(f"/program{number}.theorem") else it
        for it in (folder / "verdict").read_text().split("\0")[:-1]
    ]


def formed(words, form, folder):
    words = list(words)
    if form == "baseline":  # the rules give it no bodies
        while "--bodies" in words:
            at = words.index("--bodies")
            del words[at : at + 2]
    words[1:1] = [*FORMS[form], "--table-space", str(128 * 2**20)]
    words[words.index("--output") + 1] = str(folder / "out")
    words[words.index("--threads") + 1] = "4"
    return words


def step(words, form, may_fail=False):
    folder = Path(subprocess.check_output(["mktemp", "-d", "-p", WORK], text=True).strip())
    began = time.perf_counter()
    process = subprocess.Popen([REAL, *formed(words, form, folder)], stdout=subprocess.DEVNULL, stderr=(folder / "said").open("w"))
    checked = None
    while True:
        if checked is None and (folder / "said").stat().st_size:
            fields = Path(f"/proc/{process.pid}/stat").read_text().rsplit(")", 1)[1].split()
            checked = (time.perf_counter() - began, (int(fields[11]) + int(fields[12])) / TICKS)
        ended, status, used = os.wait4(process.pid, os.WNOHANG)
        if ended:
            break
        time.sleep(0.002)
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode and may_fail:
        print(f"left out, since its verdict fails: {(folder / 'said').read_text()[:300]!r}", flush=True)
        return None
    seconds, processor = time.perf_counter() - began, used.ru_utime + used.ru_stime
    if process.returncode or checked is None:
        sys.exit(
            f"{form}: status {process.returncode}, checked {checked}, files {sorted(it.name for it in folder.iterdir())}\n"
            + (folder / "said").read_text()[-2000:]
        )
    if form not in SAID:
        SAID[form] = (folder / "said").read_text()
        print(f"what a step with {form} says:\n{SAID[form]}", flush=True)
    digest = hashlib.sha256((folder / "out").read_bytes()).hexdigest()
    shutil.rmtree(folder)
    return {
        "seconds": seconds,
        "processor": processor,
        "check_seconds": checked[0],
        "check": checked[1],
        "mib": used.ru_maxrss / 1024,
        "sha256": digest,
    }


def report(title, all_steps, forms):
    """What one step for these forms saves of the processor time of a step for each."""
    shares, before, after = [], 0, 0
    for own in all_steps:
        apart = sum(own[form]["processor"] for form in forms)
        check = statistics.mean(own[form]["check"] for form in forms)
        together = check + sum(own[form]["processor"] - own[form]["check"] for form in forms)
        shares.append(1 - together / apart)
        before, after = before + apart, after + together
    print(
        f"{title}, {' + '.join(forms)}: {before:.1f} -> {after:.1f} processor seconds, {100 * (1 - after / before):.1f}% less "
        f"(per program {100 * min(shares):.1f} to {100 * max(shares):.1f}%, median {100 * statistics.median(shares):.1f}%)",
        flush=True,
    )


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    (WORK / "rattle/build").mkdir(parents=True)
    shutil.copy(RELEASE / "rattle-run", WORK / "rattle/rattle-run")
    (WORK / "rattle/build/release").symlink_to(RELEASE / "build/release")
    (WORK / "rattle/build/rattle").write_text(WRAPPER)
    (WORK / "rattle/build/rattle").chmod(0o755)
    found = candidates()
    print(f"{len(found)} programs of one file")
    chosen = {}
    for number, source in enumerate(found):
        if len(chosen) == PROGRAMS:
            break
        words = arguments(source, number)
        if words and step(words, "program", may_fail=True):
            chosen[str(source.relative_to(TESTS).parent.parent)] = words
    if len(chosen) < PROGRAMS:
        sys.exit(f"only {len(chosen)} programs could be used")

    alone, results = [], {}
    for name, words in chosen.items():
        rounds = [{form: step(words, form) for form in FORMS} for _ in range(ROUNDS)]
        own = {
            form: {
                what: rounds[0][form][what] if what == "sha256" else statistics.median(it[form][what] for it in rounds)
                for what in rounds[0][form]
            }
            for form in FORMS
        }
        alone.append(own)
        results[name] = rounds
        differ = len({it["sha256"] for it in own.values()})
        print(
            f"{name}: "
            + "; ".join(
                f"{form} {it['processor']:.2f} s, {it['check']:.2f} of it the check, {it['mib']:.0f} MiB"
                for form, it in own.items()
            )
            + f"; {differ} different executables",
            flush=True,
        )
    report("alone", alone, ["program", "baseline"])
    report("alone", alone, list(FORMS))

    many = os.cpu_count()
    with ThreadPoolExecutor(many) as pool:
        jobs = {(name, form): pool.submit(step, words, form) for name, words in chosen.items() for form in FORMS}
        full = [{form: jobs[name, form].result() for form in FORMS} for name in chosen]
    report(f"{many} at once", full, ["program", "baseline"])
    report(f"{many} at once", full, list(FORMS))
    Path("twins.json").write_text(json.dumps({"alone": results, "full": full}))


main()
