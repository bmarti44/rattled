"""One division of the tests for the whole run, even if a part runs again on a different machine.

For the compiler's tests only the independent job that lists the targets reads the job list, once in attempt one. It publishes the
relative times and starts, including how long machines were still queued. A retry reads that same artifact. If attempt one surely
saved none, all keep the original division, and otherwise a missing one is an error. A later view of the job list can never change
the division. No label or test result comes from the artifact.

AnTT's three shares have no such job beside them. In attempt one each can offer a complete reading
after download. Give the last reading time to appear before offering the original division.
All three, even the winner, take the one published artifact before testing. Retries only read.
"""

import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import earlier
import measure

# Time for the same work, relative to an EPYC 9V74. Estimated from the steps of full runs in December 2026.
MODELS = {"9V45": 81, "6975P": 92, "6973P": 92, "9V74": 100, "8573C": 119, "8370C": 125, "7763": 127}
MARK = "Prepare the disk, processor time "
PLAN = "test-division"
GATE = "antt-division"
KEEPER = "macos-std"
KEEP = "Keep the division for all parts and retries"
FILE = "speeds.json"
ANSWERS = 10  # seconds that GitHub has to list the jobs
# An upload can have finished a little before GitHub lists it.
SOON = (0, 1, 2, 4)
# The division is there 7 to 10 minutes after its own job starts. A part asks when its share is proved, 13 minutes after the first
# part starts at the earliest (runs 53146121848, 53159156359 and 53114260998). But in the last of these GitHub gave a job a machine
# 20 minutes late. So in the first attempt a part waits up to 29 minutes for it. Without it a sound part is red, unless its job has
# ended by then.
LATER = (60,) * 29


def model(processor):
    words = processor.partition(",")[0].replace("-", " ").split()
    return next((name for name in MODELS if name in words), "unknown")


def relative(processor):
    return MODELS.get(model(processor), 100)


def roster(jobs, parts, *, observed=None, gate=False):
    """Freeze the information available now. Without a snapshot time only exchange work among the first machines."""
    prefix = "antt / tests" if gate else "test"
    names = {f"{prefix} ({part})": part for part in range(1, parts + 1)}
    allowed = MODELS if gate else set(map(str, MODELS.values()))
    read, starts, ends, seen = {}, {}, {}, set()
    for job in jobs:
        if job["name"] not in names:
            continue
        part = names[job["name"]]
        if part in seen:
            return {}
        seen.add(part)
        if job.get("started_at") and job.get("status") != "queued":
            starts[part] = datetime.fromisoformat(job["started_at"].replace("Z", "+00:00"))
        steps = [step for step in job.get("steps") or () if step["name"].startswith(MARK)]
        if len(steps) > 1:
            return {}
        if not steps or steps[0].get("conclusion") != "success" or job.get("status") == "queued":
            continue
        step = steps[0]
        value = step["name"].removeprefix(MARK)
        if value not in allowed or not job.get("started_at") or not step.get("completed_at"):
            return {}
        read[part] = value if gate else int(value)
        ends[part] = datetime.fromisoformat(step["completed_at"].replace("Z", "+00:00"))
    if len(seen) != parts or len(read) < 2:
        return {}
    if gate:
        return read if len(read) == parts else {}
    first = min(starts.values())
    if observed is not None:
        for part in seen:
            delay = min(3600, int((starts.get(part, observed) - first).total_seconds()))
            if delay > 0 and (part in read or part not in starts):
                read[part] = f"{read.get(part, 0)}+{delay}"
        return read
    early = {part: time for part, time in read.items() if (ends[part] - first).total_seconds() <= 120}
    return early if len(early) >= 2 else {}


def decode(text, parts):
    values = text.split()
    if len(values) != parts:
        raise ValueError("invalid test division")
    for value in values:
        rate, plus, delay = value.partition("+")
        if rate not in {"0", *map(str, MODELS.values())} or (
            plus and not (delay.isascii() and delay.isdecimal() and 0 < int(delay) <= 3600)
        ):
            raise ValueError("invalid test division")
    return {p: value if "+" in value else int(value) for p, value in enumerate(values, 1) if value != "0"}


def times(parts):
    if restored := os.environ.get("RESTORED_DIVISION"):
        return decode(restored, parts)
    try:
        return decode(os.environ.get("PART_TIMES", ""), parts)
    except ValueError:
        # The workflow still runs Test after a failed step. Never silently change its assignment.
        if os.environ.get("REQUIRE_DIVISION"):
            raise
        return {}


def published(run, plan, waits):
    # Only retry the artifact, never the observation that determined its contents.
    for delay in waits:
        if delay:
            time.sleep(delay)
        with contextlib.suppress(subprocess.CalledProcessError):  # GitHub gave no answer
            if decision := record(run, plan):
                return decision
    return None


def saved(run, parts, *, allow_fixed=False, waits=SOON):
    if not (decision := published(run, PLAN, waits)):
        if not ended_without(run):
            raise ValueError("no division from attempt one. If lost, start a new run")
        # That job can save nothing more, so what GitHub lists now is final, and all parts see the same.
        if not (decision := record(run, PLAN)):
            print("Attempt one ended before it saved a division, so no part had one. Keeping the original folders")
            return None if allow_fixed else {}
    if allow_fixed and decision["times"] == "fixed":
        return None
    return decode(decision["times"], parts)


def ended_without(run):
    """Whether the job that saves the division ended in attempt one and surely didn't. It may have lost its machine or not begun."""
    jobs = [job for job in earlier.listing(f"runs/{run}/attempts/1/jobs?per_page=100", "jobs") if job["name"] == KEEPER]
    if len(jobs) != 1 or jobs[0]["status"] != "completed" or jobs[0]["conclusion"] == "success":
        return False
    return not any(step["name"] == KEEP and step["conclusion"] == "success" for step in jobs[0].get("steps") or ())


def divisions(run, plan):
    return earlier.listing(f"runs/{run}/artifacts?name={plan}&per_page=100", "artifacts")


def record(run, plan):
    """What attempt one decided, or None if GitHub doesn't list it yet."""
    items = divisions(run, plan)
    if not items:
        return None
    if len(items) != 1:
        raise ValueError("need exactly one division from attempt one. Start a new run")
    item = items[0]
    if item["name"] != plan or item["expired"] or item["workflow_run"]["id"] != run:
        raise ValueError("unexpected test division artifact")
    if plan == GATE and not item.get("digest"):
        return None  # A reservation alone cannot tell us what the winner uploaded.
    if not 0 < item["size_in_bytes"] <= 8192:
        raise ValueError("unexpected test division artifact")
    with tempfile.TemporaryDirectory() as folder:
        earlier.fetch(item, folder, FILE)  # checks GitHub's SHA-256 before reading the zip
        decision = json.loads(Path(folder, FILE).read_text(encoding="utf-8"))
    if decision["run"] != run or decision["attempt"] != 1 or decision["commit"] != os.environ["GITHUB_SHA"]:
        raise ValueError("test division belongs to another run, attempt or commit")
    return decision


def gate_offer(run):
    # The first to download can also be the first to ask before GitHub lists all three steps.
    # Bound the wait from this download, including the calls, even if the list keeps changing.
    end = time.monotonic() + 20
    while True:
        with contextlib.suppress(subprocess.CalledProcessError, ValueError, KeyError, TypeError):
            jobs = earlier.listing(f"runs/{run}/attempts/1/jobs?per_page=100", "jobs")
            if machines := roster(jobs, 3, gate=True):
                return " ".join(machines[k] for k in (1, 2, 3))
        with contextlib.suppress(subprocess.CalledProcessError):
            if divisions(run, GATE):
                return None  # Skip our upload. Only gate_decision can accept the artifact.
        left = end - time.monotonic()
        if left <= 0:
            return "fixed"
        time.sleep(min(5, left))


def gate_decision(run):
    # A competing create can fail before the winner finishes uploading. The workflow bounds
    # the whole wait including the HTTP calls. Missing evidence never means "fixed".
    if not (decision := published(run, GATE, SOON + (5,) * 10)):
        raise ValueError("no AnTT division from attempt one. Start a new run if lost")
    machines = decision["times"]
    if machines != "fixed":
        models = machines.split(" ")
        if len(models) != 3 or any(m not in MODELS for m in models):
            raise ValueError("invalid gate processors")
    return machines


def store(run, values):
    decision = {"run": run, "commit": os.environ["GITHUB_SHA"], "attempt": 1, "times": values}
    with open(FILE, "x", encoding="utf-8") as file:
        json.dump(decision, file)


def too_late(*_):
    raise TimeoutError(f"no answer in {ANSWERS} seconds")


def main(arg, role=None):
    if arg == "gate-host":
        print(f"model={model(measure.processor())}")
        return
    if arg == "host":
        print(f"time={relative(measure.processor())}")
        return
    run = int(os.environ["GITHUB_RUN_ID"])
    if arg == "gate-offer" and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
        if proposal := gate_offer(run):
            store(run, proposal)
            print("publish=true")
        return
    if arg == "gate-take":
        print(f"machines={gate_decision(run)}")
        return
    parts = int(arg)
    if role == "fixed" and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
        return store(run, "fixed")
    first = os.environ["GITHUB_RUN_ATTEMPT"] == "1"
    publish = role == "publish" and first
    if publish:
        signal.signal(signal.SIGALRM, too_late)
        signal.setitimer(signal.ITIMER_REAL, ANSWERS)
        try:
            jobs = earlier.listing(f"runs/{run}/attempts/1/jobs?per_page=100", "jobs")
            readings = roster(jobs, parts, observed=datetime.now(timezone.utc))
        except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError) as error:
            print(f"Keeping the original folders. Could not read processor times. {error}")
            readings = {}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    elif role in ("publish", "use"):
        readings = saved(run, parts, waits=SOON + LATER if first else SOON)
    elif role == "restore" and os.environ["GITHUB_RUN_ATTEMPT"] != "1":
        # The compiler ran again. Nobody takes a proof, but a previously assigned folder stays put.
        readings = saved(run, parts, allow_fixed=True)
        if readings is None:
            return
    else:
        raise ValueError(f"unknown role {role}")
    values = " ".join(str(readings.get(p, 0)) for p in range(1, parts + 1))
    if publish:
        store(run, values)
    if role == "restore":
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
            print(f"times={values}", file=file)
        return
    print("First attempt, relative time + seconds after first start (0+delay still queued, 0 stays put):", values)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
        print(f"PART_TIMES={values}", file=file)


if __name__ == "__main__":
    main(*sys.argv[1:])
