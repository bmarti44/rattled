"""One division of the tests for the whole run, even if a part runs again on a different machine.

Each part puts its processor's relative time in the name of an early step. After proving their shares the parts
can see those steps in the same list of jobs as shares.py uses. The job that independently lists the targets
reads it too. Never take a list of targets or a result from a machine on the strength of these numbers.
"""

import os
import sys
from datetime import datetime

import earlier
import measure

# Time for the same work, relative to an EPYC 9V74. Estimated from the steps of full runs in December 2026.
MODELS = {"9V45": 81, "6975P": 92, "6973P": 92, "9V74": 100, "8573C": 119, "8370C": 125, "7763": 127}
MARK = "Prepare the disk, processor time "


def relative(processor):
    model = processor.partition(",")[0].replace("-", " ").split()
    return next((time for name, time in MODELS.items() if name in model), 100)


def roster(jobs, parts):
    """Only machines that prepared in the first two minutes exchange folders. Never wait for a late machine."""
    names = {f"test ({part})": part for part in range(1, parts + 1)}
    read, starts, ends, seen = {}, [], {}, set()
    for job in jobs:
        if job["name"] not in names:
            continue
        part = names[job["name"]]
        if part in seen:
            return {}
        seen.add(part)
        if job.get("started_at") and job.get("status") != "queued":
            starts.append(datetime.fromisoformat(job["started_at"].replace("Z", "+00:00")))
        steps = [step for step in job.get("steps") or () if step["name"].startswith(MARK)]
        if len(steps) > 1:
            return {}
        if not steps or steps[0].get("conclusion") != "success" or job.get("status") == "queued":
            continue
        step = steps[0]
        value = step["name"].removeprefix(MARK)
        if value not in map(str, MODELS.values()) or not job.get("started_at") or not step.get("completed_at"):
            return {}
        read[part] = int(value)
        ends[part] = datetime.fromisoformat(step["completed_at"].replace("Z", "+00:00"))
    if len(seen) != parts or len(read) < 2:
        return {}
    first = min(starts)
    early = {part: time for part, time in read.items() if (ends[part] - first).total_seconds() <= 120}
    return early if len(early) >= 2 else {}


def times(parts):
    values = os.environ.get("PART_TIMES", "").split()
    if len(values) != parts or not set(values) <= {"0", *map(str, MODELS.values())}:
        return {}
    return {p: int(value) for p, value in enumerate(values, 1) if value != "0"}


def main(arg):
    if arg == "host":
        print(f"time={relative(measure.processor())}")
        return
    run = int(os.environ["GITHUB_RUN_ID"])
    jobs = earlier.listing(f"runs/{run}/attempts/1/jobs?per_page=100", "jobs")
    parts = int(arg)
    readings = roster(jobs, parts)
    values = " ".join(str(readings.get(p, 0)) for p in range(1, parts + 1))
    print("First attempt, time per part relative to 100 (0 keeps its folders):", values)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
        print(f"PART_TIMES={values}", file=file)


if __name__ == "__main__":
    main(*sys.argv[1:])
