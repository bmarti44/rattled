#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compares AnTT's test programs as they are compiled today with those whose lower crates are compiled for speed.

    levels.py options           the options that the new one gives Cargo, one on each line
    levels.py build WHICH       builds all test programs of the checkout WHICH (old or new), and runs its doc-tests
    levels.py lists             whether both builds have the same tests, name by name
    levels.py stack WHICH       the tests of a small stack, by themselves
    levels.py pass N WHICH      runs one share of the tests, for the Nth time
    levels.py report            what there is to say. It fails if a test did, or if the passes didn't run the same tests

It runs in the folder that holds both checkouts, and keeps what it finds in `kept`. Both have the same tools, and par_tests.py notes
a little more here: the names of the tests that ran, and the largest process of each start.
"""

import json
import os
import re
import runpy
import signal
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path.cwd()
KEPT = HERE / "kept"
SHARE = os.environ.get("SHARE", "1/3")
SKIPPED = "tools/par-tests/landing-skip-tests.txt"
STACK = (
    "tests::modules::a_declaration_keyed_inside_many_blocks_does_not_overflow_the_stack",
    "tests::the_elaborators_own_work::a_limit_refuses_dear_work_for_a_blank_as_a_limit",
    "tests::faults::the_end_of_the_stack_loses_no_run",
)
NOTES = (  # what par_tests.py says, and what it notes beside that here
    (
        '''    note(times, "program", round(took, 2), round(used.ru_utime + used.ru_stime, 2), p["name"])\n''',
        '''    note(times, "start", round(took, 2), round(used.ru_utime + used.ru_stime, 2), used.ru_maxrss, p["shown"])\n''',
    ),
    (
        "        ran = told_of(log.name)\n",
        '''        for name, _ in ran:\n            note(times, "ran", p.get("of", p["name"]), name)\n''',
    ),
)


def folder(which):
    return Path.home() / ".cache/antt-trial" / which


def settings(which):
    """As devloop.sh gives them, with a build folder of its own for each of the two."""
    at = folder(which)
    of = {"CARGO_TARGET_DIR": "target", "CARGO_BUILD_BUILD_DIR": "build", "ANTT_CACHE_DIR": "antt-cache"}
    return os.environ | {name: str(at / it) for name, it in of.items()} | {"CARGO_INCREMENTAL": "0"}


def levels(which):
    """The options that devloop.sh itself gives Cargo."""
    script = (HERE / which / "antt/devloop.sh").read_text()
    found = re.search(r"(?ms)^LEVELS=\(\)\n.*?^done\n", script)
    if bool(found) != (which == "new"):
        raise SystemExit(f"{which} has {'no' if which == 'new' else 'its own'} LEVELS")
    if not found:
        return []
    done = subprocess.run(["bash", "-euc", found[0] + 'printf "%s\\n" "${LEVELS[@]}"'], check=True, capture_output=True, text=True)
    return done.stdout.splitlines()


def noting(which):
    file = HERE / which / "antt/tools/par-tests/par_tests.py"
    text = file.read_text()
    for said, more in NOTES:
        if more not in text:
            assert text.count(said) == 1, said
            text = text.replace(said, said + more)
    file.write_text(text)


def memory():
    """What the machine holds in memory that no file backs, and in swap, in KiB."""
    try:
        found = dict(re.findall(r"(\w+): +(\d+) kB", Path("/proc/meminfo").read_text()))
    except OSError:
        return 0, 0
    return int(found["AnonPages"]) + int(found["Shmem"]), int(found["SwapTotal"]) - int(found["SwapFree"])


def measured(name, command, which, out=None):
    """Runs it in the checkout's antt/ and keeps its times and the peaks of memory."""
    KEPT.mkdir(exist_ok=True)
    peaks, ended = [memory()], threading.Event()

    def look():
        while not ended.wait(0.5):
            peaks.append(memory())

    print(f"== {name}", flush=True)
    watcher, began = threading.Thread(target=look), time.monotonic()
    watcher.start()
    with open(out, "w", encoding="utf-8") if out else open(os.devnull) as file:
        child = subprocess.Popen(
            command, cwd=HERE / which / "antt", env=settings(which), stdout=file if out else None, stderr=subprocess.STDOUT if out else None
        )
        _, status, used = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    ended.set()
    watcher.join()
    found = {
        "status": child.returncode,
        "clock": round(time.monotonic() - began, 1),
        "processor": round(used.ru_utime + used.ru_stime, 1),
        "system": round(used.ru_stime, 1),
        "largest": used.ru_maxrss,
        "before": peaks[0][0],
        "memory": max(it[0] for it in peaks),
        "swap": max(it[1] for it in peaks),
    }
    (KEPT / f"{name}.json").write_text(json.dumps(found))
    print(f"   {name}: {found}", flush=True)
    return child.returncode


def build(which):
    noting(which)
    folder(which).mkdir(parents=True, exist_ok=True)
    tool, options = ["python3", "tools/par-tests/par_tests.py"], ["--workspace", *levels(which)]
    print(which, options)
    subprocess.run(["cargo", "fetch", "--locked"], cwd=HERE / which / "antt", env=settings(which), check=True)
    programs, times = folder(which) / "test-programs.json", KEPT / f"build-{which}.tsv"
    KEPT.mkdir(exist_ok=True)
    status = measured(f"build-{which}", [*tool, "build", str(programs), "--times", str(times), "--", *options], which)
    status = status or measured(f"docs-{which}", ["cargo", "test", *options, "--doc"], which)
    subprocess.run(["du", "-sh", str(folder(which))], check=False)
    return status


def programs(which):
    return json.loads((folder(which) / "test-programs.json").read_text())


def listed(which):
    found = []
    for it in programs(which):
        if it.get("harness"):
            for only in ([], ["--ignored"]):
                done = subprocess.run([it["program"], "--list", *only], cwd=it["folder"], capture_output=True, text=True, check=True)
                found += [f"{it['name']} {line}{' (ignored)' * bool(only)}" for line in done.stdout.splitlines() if line.endswith((": test", ": benchmark"))]
        else:
            found.append(f"{it['name']} has no harness")
    return sorted(found)


def lists():
    both = [listed(which) for which in ("old", "new")]
    KEPT.mkdir(exist_ok=True)
    for which, names in zip(("old", "new"), both):
        (KEPT / f"names-{which}.txt").write_text("\n".join(names) + "\n")
    print(f"old lists {len(both[0])} tests, and new {len(both[1])}: {'the same' if both[0] == both[1] else 'THEY DIFFER'}")
    for name in sorted({*both[0]} ^ {*both[1]})[:50]:
        print("   only one has", name)
    return both[0] != both[1]


def stack(which):
    [unit] = [it for it in programs(which) if it["name"] == "antt-elab:antt_elab (unit tests)"]
    inside = ["sh", "-c", 'cd "$0" && CARGO_MANIFEST_DIR=$PWD exec "$@"', unit["folder"], unit["program"]]
    log = KEPT / f"stack-{which}.log"
    status = measured(f"stack-{which}", [*inside, "--exact", "--include-ignored", "--test-threads=1", *STACK], which, log)
    print(log.read_text(errors="replace")[-3000:])
    return status or f"test result: ok. {len(STACK)} passed; 0 failed;" not in log.read_text(errors="replace")


def share(number, which):
    subprocess.run(["rm", "-rf", settings(which)["ANTT_CACHE_DIR"]], check=True)
    name = f"pass-{number}-{which}"
    (KEPT / f"{name}.tsv").unlink(missing_ok=True)
    command = ["python3", "tools/par-tests/par_tests.py", "run", str(folder(which) / "test-programs.json")]
    command += ["--times", str(KEPT / f"{name}.tsv"), "--ignored", SKIPPED, "--share", SHARE, "--account", str(KEPT / f"{name}.account")]
    status = measured(name, command, which, KEPT / f"{name}.log")
    print("\n".join((KEPT / f"{name}.log").read_text(errors="replace").splitlines()[-12:] if status else []))
    return 0  # the report fails, when all passes have run


def rows(file, kind):
    return [line.split("\t")[1:] for line in file.read_text().splitlines() if line.startswith(kind + "\t")] if file.exists() else []


def report():
    wrong, gib = [], 1 << 20
    print("| | Status | Clock, min | Processor, min | of it the system | Largest process, GiB | Memory, GiB | Swap, GiB |\n|---|---|---|---|---|---|---|---|")
    files = sorted(KEPT.glob("*.json"))
    found = {it.stem: json.loads(it.read_text()) for it in files}
    for name, it in found.items():
        cells = [it["clock"] / 60, it["processor"] / 60, it["system"] / 60, it["largest"] / gib, it["memory"] / gib, it["swap"] / gib]
        print(f"| {name} | {it['status']} | " + " | ".join(f"{cell:.2f}" for cell in cells) + " |")
        wrong += [f"{name} ended with status {it['status']}"] * (it["status"] != 0)
    passes = {which: sorted(name for name in found if name.startswith("pass-") and name.endswith(which)) for which in ("old", "new")}
    wrong += [f"{which} ran {len(names)} times, and not twice" for which, names in passes.items() if len(names) != 2]
    for what in ("clock", "processor", "memory"):
        mean = {which: sum(found[name][what] for name in names) / len(names) for which, names in passes.items() if names}
        if len(mean) == 2 and mean["old"]:
            print(f"The passes' mean {what}: {mean['old']:.0f} -> {mean['new']:.0f}, {100 * (mean['new'] / mean['old'] - 1):+.1f}%")
    ran = {name: Counter(tuple(row) for row in rows(KEPT / f"{name}.tsv", "ran")) for names in passes.values() for name in names}
    accounts = {name: json.loads((KEPT / f"{name}.account").read_text()) for name in ran if (KEPT / f"{name}.account").exists()}
    first = next(iter(ran), None)
    for name, tests in ran.items():
        print(f"{name}: {len(tests)} tests ran by name, {sum(tests.values())} times in all")
        if tests != ran[first] or not tests:
            different = (tests - ran[first]) + (ran[first] - tests)
            wrong.append(f"{name} didn't run the tests of {first}: {sorted(different)[:20]}")
        if accounts.get(name) != accounts.get(first) or name not in accounts:
            wrong.append(f"{name} has another account than {first}")
    starts = defaultdict(lambda: {"old": [], "new": []})
    for which, names in passes.items():
        for name in names:
            for _, processor, largest, shown in rows(KEPT / f"{name}.tsv", "start"):
                starts[shown][which].append((float(processor), int(largest) / gib))
    mean = lambda each, n: sum(it[n] for it in each) / len(each) if each else float("nan")  # noqa: E731
    print("\n| Start | Processor, s, old | new | | Largest process, GiB, old | new |\n|---|---|---|---|---|---|")
    for shown, both in sorted(starts.items(), key=lambda it: -mean(it[1]["old"], 0))[:40]:
        old, new = both["old"], both["new"]
        by = 100 * (mean(new, 0) / mean(old, 0) - 1) if old and new and mean(old, 0) else float("nan")
        print(f"| `{shown[:110]}` | {mean(old, 0):.0f} | {mean(new, 0):.0f} | {by:+.1f}% | {mean(old, 1):.2f} | {mean(new, 1):.2f} |")
    units = {which: {what: float(seconds) for _, seconds, what in rows(KEPT / f"build-{which}.tsv", "unit")} for which in ("old", "new")}
    if all(units.values()):
        print(f"\nCompiled crates and programs, by the clock of each: {sum(units['old'].values()):.0f} s -> {sum(units['new'].values()):.0f} s")
        more = sorted(((units["new"].get(what, 0) - units["old"].get(what, 0), what) for what in {*units["old"], *units["new"]}), key=lambda it: -abs(it[0]))
        for seconds, what in more[:25]:
            print(f"   {seconds:+7.1f} s  {what}")
    for it in wrong:
        print("WRONG:", it)
    return bool(wrong)


def main(does="", *given):
    known = {"options": lambda: print("\n".join(levels("new"))) or 0, "build": build, "lists": lists, "stack": stack, "pass": share, "report": report}
    if does not in known:
        raise SystemExit(__doc__)
    return int(known[does](*given))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
