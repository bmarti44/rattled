#!/usr/bin/env python3
"""ordinary.py: the session tests under the load of the red run, in both forms, with the time of each wait.

In the job `tests (others 1/3)` of run 53007288666 Bazel ran three tests at once: //tests/config:effort_test for 49 minutes, and
beside it first_answer_test (381 s), kept_sessions_test (359 s), and one more before and after. This is the same call of Bazel
with those tests alone. Each form's two targets run $TIMES times. It ends as soon as they have, and doesn't wait for effort_test."""

import os
import re
import signal
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

times = int(os.environ.get("TIMES", "3"))
rattle = Path(__file__).resolve().parents[1] / "rattle"
FORMS = {"new": ("first_answer_test", "kept_sessions_test"), "old": ("old_first_answer_test", "old_kept_sessions_test")}
SESSIONS = [f"//tests/unproved:{name}" for names in FORMS.values() for name in names]
labels = ["//tests/config:effort_test", *SESSIONS, "//tests/unproved:same_bytes_test", "//tests/unproved:past_memory_test", "//tests/unproved:kept_crates_test"]
Path("targets").write_text("\n".join(labels), encoding="utf-8")


def bazel(*words, **options):
    return subprocess.run(["bazelisk", *words], cwd=rattle, check=True, **options)


# As run.py of that job does, with the options of its call for the tests that aren't proofs.
bazel("version")
# That job had built all of this before it came to the session tests.
bazel("build", "--noshow_progress", "--norun_validations", *labels)
logs = Path(bazel("info", "bazel-testlogs", capture_output=True, text=True).stdout.strip()) / "tests/unproved"
began = time.time()
child = subprocess.Popen(
    ["bazelisk", "test", "--noshow_progress", "--norun_validations", "--test_timeout=3600,3600,10800,14400", "--test_output=summary",
     *(f"--runs_per_test={re.escape(label)}$@{times}" for label in SESSIONS), f"--profile={Path('profile.gz').resolve()}",
     f"--target_pattern_file={Path('targets').resolve()}"],
    cwd=rattle,
)


def folders(name):
    return [logs / name / (f"run_{it}_of_{times}" if times > 1 else "") for it in range(1, times + 1)]


wanted = [it / "test.xml" for names in FORMS.values() for name in names for it in folders(name)]
with Path("load.txt").open("w", encoding="utf-8") as load:
    while child.poll() is None:
        print(f"{time.time() - began:.0f} {Path('/proc/loadavg').read_text().strip()}", file=load, flush=True)
        if all(it.exists() for it in wanted):
            child.send_signal(signal.SIGINT)
            child.wait()
            break
        time.sleep(10)

# What a wait may take is `answer`'s own limit, and for `until_it` the number of its looks, 1500 with a pause of 20 ms.
lines, red, waits, margins = [], defaultdict(list), defaultdict(list), defaultdict(list)
for form, names in FORMS.items():
    for name in names:
        for turn, folder in enumerate(folders(name), 1):
            log = folder / "test.log"
            if not log.exists():
                red[form].append(f"{name} {turn}: did not run")
                continue
            text = log.read_text(encoding="utf-8", errors="replace")
            failed = re.findall(r"^in the case '(.*)' with \d threads: (.*)$", text, re.M)
            end = re.search(r"^(\d+) cases failed, after (\d+) seconds$", text, re.M)
            lines.append(f"{form} {name} {turn}: " + (f"{end[1]} cases failed, after {end[2]} s" if end else "it ended early"))
            lines += [f"    {title}: {what}" for title, what in failed]
            if failed or not end or end[1] != "0":
                red[form].append(f"{name} {turn}")
            for kind, _, took, limit, what, title in re.findall(r"^TOOK (\w+)\|(.*?)\|(\d+)\|([\d.]+)\|(.*?)\|(.*)$", text, re.M):
                part = int(took) / 1000 / float(limit) if kind == "answer" else int(limit) / 1500
                # A wait of a few seconds is for an answer that must not come.
                if kind == "until" or float(limit) >= 10:
                    waits[form, title, f"answer {limit}, {what}" if kind == "answer" else f"until {what}"].append((part, int(took) / 1000))
            for peak, limit in re.findall(r"^MARGIN peak (\d+) limit (\d+)", text, re.M):
                margins[form].append((int(peak) - int(limit)) / 2**20)

lines.append("")
for form in FORMS:
    lines.append(f"{form}: {len(red[form])} of {2 * times} runs red" + (f" ({', '.join(red[form])})" if red[form] else ""))
    if margins[form]:
        lines.append(f"{form}: the peak of the memory passed the limit by {min(margins[form]):.1f} MiB at least, {max(margins[form]):.1f} at most, {len(margins[form])} times")
lines += ["", "Waits that took more than a sixth of their limit in some run: the share, the seconds, how often"]
for (form, title, what), found in sorted(waits.items(), key=lambda it: -max(it[1])[0]):
    part, took = max(found)
    if part > 1 / 6:
        lines.append(f"{part:6.0%} {took:7.1f} s {len(found):3} times  {form}: {title}: {what}")
print("\n".join(lines))
with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a", encoding="utf-8") as file:
    file.write("\n".join(f"    {line}" for line in lines) + "\n")
subprocess.run(["tar", "czhf", "logs.tgz", "-C", logs, *(name for names in FORMS.values() for name in names)], check=False)
sys.exit(1 if red["new"] else 0)
