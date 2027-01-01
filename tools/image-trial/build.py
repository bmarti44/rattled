# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Time just build_image. Sample the entire build session, including concurrent rustc jobs."""

import contextlib
import resource
import subprocess
import sys
import time
from pathlib import Path

from compare import need, write


def memory(session):
    total = {"Rss": 0, "Pss": 0, "SwapPss": 0}
    for task in Path("/proc").glob("[0-9]*"):
        try:
            # /proc/<pid>/stat has a parenthesized command that can itself contain spaces.
            if int((task / "stat").read_text().rsplit(")", 1)[1].split()[3]) != session:
                continue
            for row in (task / "smaps_rollup").read_text().splitlines():
                key, val = row.split(":", 1) if ":" in row else ("", "")
                if key in total:
                    total[key] += int(val.split()[0])
        except (FileNotFoundError, ProcessLookupError):
            continue
    return total


def run(out, command):
    peak = dict.fromkeys(["Rss", "Pss", "SwapPss"], 0)
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    with (out / "memory.tsv").open("w") as f, subprocess.Popen(command, start_new_session=True) as child:
        print("seconds\trss_kib\tpss_kib\tswap_pss_kib", file=f)
        while child.poll() is None:
            current = memory(child.pid)
            print(round(time.monotonic() - start, 3), *current.values(), file=f, sep="\t")
            for k, n in current.items():
                peak[k] = max(peak[k], n)
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(timeout=0.5)
        status = child.returncode
    elapsed = time.monotonic() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    data = dict(
        wall=elapsed,
        user=after.ru_utime - before.ru_utime,
        system=after.ru_stime - before.ru_stime,
        peak_kib=peak,
        largest_kib=after.ru_maxrss,
        status=status,
    )
    write(out / "time.json", data)
    print(data, flush=True)
    need(status == 0 and peak["Pss"] > 0, "failed or no build memory samples")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2:])
