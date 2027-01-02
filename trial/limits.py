# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Do three programs accept and refuse the same at the same step limits?

limits.py PROGRAMS OUT PROJECT:STEPS:COUNT...

PROGRAMS has main, engine and join. Each reports on PROJECT without a limit of ours. The dearest task has to take STEPS. Then come the COUNT
highest of the steps that the dearest tasks of its modules take, STEPS among them. With each of these as the limit, and with one step less, the
reports have to be equal in all but the time and the kernel's build id. At one step less something more is stopped, in each program.
"""

import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ARMS = ["main", "engine", "join"]


def report(program, project, limit=None):
    """What the program says of the project, without the time and the kernel's build id."""
    command = [str(program), "report", "-j", "1", "--no-cache"]
    command += [] if limit is None else ["--step-limit", str(limit)]
    done = subprocess.run([*command, project], capture_output=True, text=True)
    if done.returncode not in (0, 3):
        raise SystemExit(f"{program} on {project} at {limit}: status {done.returncode}, {done.stderr[-500:]}")
    found = json.loads(done.stdout)
    del found["seconds"], found["antt"]["kernel_build"]
    if found["exit_status"] != done.returncode or limit not in (None, found["limits"]["steps"]):
        raise SystemExit(f"{program} on {project} at {limit}: it says status {found['exit_status']}, {found['limits']['steps']} steps")
    return found


def same(programs, project, limit=None):
    """The one report of all three programs."""
    first, *others = (report(programs / arm, project, limit) for arm in ARMS)
    for arm, other in zip(ARMS[1:], others):
        if other != first:
            parts = [key for key in first.keys() | other.keys() if first.get(key) != other.get(key)]
            raise SystemExit(f"{project} at {limit}: {arm} differs from main in {sorted(parts)}")
    return first


def judged(found):
    """All that a report says, but the limits that it was given."""
    return {key: value for key, value in found.items() if key != "limits"}


def stopped(found):
    return sum(module["verdict"] == "step-limit" for module in found["modules"])


def pair(programs, project, steps):
    below, at = (same(programs, project, limit) for limit in (steps - 1, steps))
    if judged(below) == judged(at):
        raise SystemExit(f"{project}: the limits {steps - 1} and {steps} make no difference")
    return [
        {
            "project": project,
            "limit": limit,
            "verdict": found["verdict"],
            "modules stopped": stopped(found),
            "report": hashlib.sha256(json.dumps(found, sort_keys=True).encode()).hexdigest(),
        }
        for limit, found in ((steps - 1, below), (steps, at))
    ]


def main(programs, out, *asked):
    sums = {hashlib.sha256((programs / arm).read_bytes()).hexdigest() for arm in ARMS}
    if len(sums) != len(ARMS):
        raise SystemExit("two of the programs are the same")
    rows = []
    for project, steps, count in (it.rsplit(":", 2) for it in asked):
        whole = same(programs, project)
        tasks = [module["steps"]["largest_task"] for module in whole["modules"] if module.get("steps")]
        found = sorted({steps for task in tasks for steps in task.values() if steps > 1}, reverse=True)
        if whole["verdict"] != "accepted" or found[0] != int(steps):
            raise SystemExit(f"{project}: {whole['verdict']}, its dearest task takes {found[0]} steps and not {steps}")
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            pairs = list(pool.map(lambda steps: pair(programs, project, steps), found[: int(count)]))
        if [row["verdict"] for row in pairs[0]] != ["step-limit", "accepted"]:
            raise SystemExit(f"{project}: at {steps} steps and one less it says {[row['verdict'] for row in pairs[0]]}")
        rows += [row for both in pairs for row in both]
        for row in pairs[0]:
            print(f"{project} at {row['limit']}: {row['verdict']}, {row['report']}")
        print(f"{project}: {len(pairs)} pairs of limits from {found[0]} down to {found[len(pairs) - 1]}, the three programs say the same", flush=True)
    (out / "limits.json").write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), *sys.argv[3:])
