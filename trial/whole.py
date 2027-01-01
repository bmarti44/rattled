#!/usr/bin/env python3
"""whole.py beside|alone: the session tests through Bazel, several times each. Every run has to be green.

beside: with the load of the red run. In the job `tests (others 1/3)` of run 53007288666 Bazel ran three tests at once, and one
of them, //tests/config:effort_test, went on beside both session tests. This is that job's call of Bazel. It ends as soon as
the session tests have, and doesn't wait for effort_test.
alone: one test at a time, and nothing beside it."""

import os
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
TURNS = {
    "beside": {"first_answer_test": 3, "kept_sessions_test": 3, "past_memory_test": 2},
    "alone": {"first_answer_test": 1, "kept_sessions_test": 1, "past_memory_test": 1},
}
DEADLINE = 62 * 60
BESIDE = ["//tests/config:effort_test", "//tests/unproved:same_bytes_test", "//tests/unproved:kept_crates_test"]


def bazel(*words, **options):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, **options)


def folder(logs, name, turn, turns):
    return logs / name / (f"run_{turn}_of_{turns}" if turns > 1 else "")


def run(way, turns):
    labels = [f"//tests/unproved:{name}" for name in turns]
    chosen = labels if way == "alone" else [BESIDE[0], *labels, *BESIDE[1:]]
    patterns = Path("targets").resolve()
    patterns.write_text("\n".join(chosen), encoding="utf-8")
    # That job had built all of this before it came to the session tests.
    bazel("build", "--noshow_progress", "--norun_validations", *chosen)
    logs = Path(bazel("info", "bazel-testlogs", capture_output=True, text=True).stdout.strip()) / "tests/unproved"
    words = ["--noshow_progress", "--norun_validations", "--test_timeout=3600,3600,10800,14400", "--test_output=summary"]
    words += [f"--runs_per_test={re.escape(label)}$@{count}" for label, count in zip(labels, turns.values(), strict=True)]
    words += ["--local_test_jobs=1"] if way == "alone" else []
    child = subprocess.Popen(["bazelisk", "test", *words, f"--target_pattern_file={patterns}"], cwd=RATTLE)
    wanted = [folder(logs, name, turn, count) / "test.xml" for name, count in turns.items() for turn in range(1, count + 1)]
    began = time.time()
    with Path("load.txt").open("w", encoding="utf-8") as load:
        while child.poll() is None:
            print(f"{time.time() - began:.0f} {Path('/proc/loadavg').read_text().strip()}", file=load, flush=True)
            # The job ends after 75 minutes, and then nothing would say what was red.
            if (way == "beside" and all(it.exists() for it in wanted)) or time.time() - began > DEADLINE:
                child.send_signal(signal.SIGINT)
                child.wait()
                break
            time.sleep(10)
    return logs


def report(logs, turns):
    """What to print, and how many runs weren't green."""
    lines, red, waits, margins, held, notes = [], 0, [], [], {}, Counter()
    for name, count in turns.items():
        good = 0
        for turn in range(1, count + 1):
            log = folder(logs, name, turn, count) / "test.log"
            text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            failed = re.findall(r"^in the case '(.*)' with \d threads: (.*)$", text, re.MULTILINE)
            end = re.search(r"^(\d+) cases failed, after (\d+) seconds$", text, re.MULTILINE)
            no_start = text.count("Exec format error")
            is_good = end is not None and end[1] == "0" and not failed and not no_start
            good += is_good
            what = f"{end[1]} cases failed, after {end[2]} s" if end else "ended early" if text else "did not run"
            lines.append(f"{'green' if is_good else 'RED  '} {name} {turn}: {what}")
            lines += [f"    {title}: {said}" for title, said in failed]
            lines += [f"    {no_start} times a program could not start here"] * (no_start > 0)
            waits += [
                (int(took) / 1000, float(limit), kind, what, title)
                for kind, took, limit, what, title in re.findall(
                    r"^TOOK (\w+)\|(\d+)\|([\d.]+)\|(.*?)\|(.*)$", text, re.MULTILINE
                )
            ]
            for crates, wanted, title in re.findall(r"^HELD (\d+) wanted (\d+)\|(.*)$", text, re.MULTILINE):
                held.setdefault((title, int(wanted)), []).append(int(crates))
            # What the test itself says about its margins.
            notes.update(re.findall(r"^(?!HELD|TOOK).*(?: of 31 crates| has answered, and what is due|the first process has held|the save was done before).*$", text, re.MULTILINE))
            margins += [
                ((int(peak) - int(limit)) / 2**20, int(limit) / 2**20)
                for peak, limit in re.findall(r"^MARGIN peak (\d+) limit (\d+)", text, re.MULTILINE)
            ]
        lines.append(f"{name}: {good} of {count} green")
        red += count - good
    # A wait of a few seconds is for an answer that must not come.
    for title, chosen in (
        ("what a save brings", [it for it in waits if it[2] == "until" and it[1] == 60]),
        ("`until_it` elsewhere", [it for it in waits if it[2] == "until" and it[1] != 60]),
        ("an answer that has to come", [it for it in waits if it[2] == "answer" and it[1] >= 30]),
    ):
        if chosen:
            took, limit, _, what, case = max(chosen)
            lines.append(f"longest wait for {title}: {took:.1f} of {limit:.0f} s, of {len(chosen)} ({what}; {case})")
    if later := [it[0] for it in waits if it[2] == "later"]:
        lines.append(f"{len(later)} saves began {min(later):.2f} to {max(later):.2f} s after the answer")
    kinds = Counter(it[3] for it in waits if it[2] == "save")
    lines.append(f"what the processes said that they were for: {dict(kinds)}")
    for limit in sorted({it[1] for it in waits if it[2] == "save"}):
        began = sorted((took, case) for took, most, kind, _, case in waits if kind == "save" and most == limit)
        half, last = began[len(began) // 2][0], "; ".join(f"{took:.2f} {case}" for took, case in began[-3:])
        lines.append(
            f"{len(began)} saves with a limit of {limit:.0f} s began {began[0][0]:.2f} to {began[-1][0]:.2f} s after the build, half by {half:.2f}; the last: {last}"
        )
    for (title, wanted), crates in held.items():
        lines.append(f"a save stood still with {min(crates)} to {max(crates)} crates of 31, {len(crates)} times, {wanted} wanted: {title}")
    lines += [f"{count} times: {note}" for note, count in sorted(notes.items())]
    if margins:
        lines.append(
            f"the peak of the memory was past the limit by {min(margins)[0]:.1f} to {max(margins)[0]:.1f} MiB, {len(margins)} times; "
            f"the limit was {min(it[1] for it in margins):.1f} to {max(it[1] for it in margins):.1f} MiB"
        )
    return lines, red


def main():
    way = sys.argv[1]
    turns = TURNS[way]
    logs = Path(sys.argv[2]) if len(sys.argv) > 2 else run(way, turns)
    lines, red = report(logs, turns)
    print("\n".join([f"== {way}", *lines]))
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a", encoding="utf-8") as file:
        file.write("\n".join(f"    {line}" for line in [way, *lines]) + "\n")
    subprocess.run(["tar", "czhf", "logs.tgz", "-C", logs, *turns], check=False)
    return red != 0


if __name__ == "__main__":
    sys.exit(main())
