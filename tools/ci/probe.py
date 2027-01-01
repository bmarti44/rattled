# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. Compare recorder on/off on one runner, then measure function and caller coverage on real programs."""

import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import samples


def start(folder):
    os.environ["RUNNER_TEMP"] = str(folder)
    samples.main("start")


def saved(number):
    path = Path("costs-samples.json.gz").rename(f"probe-{number}.json.gz")
    with gzip.open(path) as file:
        data = json.load(file)
    print(number, data["status"], "CPU", data["cpu"], "looks", data["looks"], "bytes", path.stat().st_size, flush=True)
    return data


def compare(program):
    times, answers, cost, capacity, hits = [], set(), 0, 0, []
    for number, mode in enumerate(("old", "new", "new", "old")):
        with tempfile.TemporaryDirectory() as root:
            began = time.monotonic()
            if mode == "new":
                start(root)
            workers = [subprocess.Popen([program], stdout=subprocess.PIPE) for _ in range(4)]
            for worker in workers:
                answers.add(worker.communicate()[0])
                if worker.returncode:
                    sys.exit("workload failed")
            if mode == "new":
                samples.main("stop")
            elapsed = time.monotonic() - began
            times.append(elapsed)
            print(number, mode, "seconds including startup and shutdown", elapsed, flush=True)
            if mode == "new":
                data = saved(number)
                cost += data["cpu"]
                capacity += data["processors"] * data["seconds"]
                pids = {worker.pid for worker in workers}
                count = sum(n for _, pid, _, leaf, _, n in data["rows"] if pid in pids and data["symbols"][leaf] == "mix_numbers")
                print(number, "mix_numbers", count, "expected approximately", round(4 * elapsed * samples.RATE), flush=True)
                hits.append(count if data["series"] and not data["dropped"] else 0)
    print("sampler share of capacity (%)", cost * 100 / capacity)
    print("elapsed change (%)", ((times[1] + times[2]) / (times[0] + times[3]) - 1) * 100)
    return len(answers) == 1 and cost < capacity * 0.01 and all(hits)


def build(folder, frames, pids):
    """Use the PID of each rustc invocation. The names of its worker threads differ."""
    wrapper = folder / "count-rustc"
    wrapper.write_text('#!/bin/sh\necho "$$" >> "$RUSTC_PIDS"\nexec "$@"\n')
    wrapper.chmod(0o700)
    log = folder / f"pids-{frames}"
    command = [
        "cargo",
        "test",
        "--frozen",
        "--no-run",
        "-p",
        "antt-judge",
        "--test",
        "antt_judge_runs",
        "--message-format=json-render-diagnostics",
        "--config",
        f'build.rustflags=["-Cforce-frame-pointers={frames}"]',
    ]
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        check=True,
        cwd="antt",
        env={**os.environ, "RUSTC_WRAPPER": str(wrapper), "RUSTC_PIDS": str(log), "CARGO_INCREMENTAL": "0"},
    )
    pids["rustc"].update(map(int, log.read_text().split()))
    messages = map(json.loads, result.stdout.splitlines())
    [binary] = [item["executable"] for item in messages if item.get("executable") and item["target"]["name"] == "antt_judge_runs"]
    return binary


def run(pids, label, command, cwd="."):
    with subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE) as process:
        pids[label].add(process.pid)
        answer = process.communicate()[0]
        if process.returncode:
            sys.exit(f"{label} failed with {process.returncode}")
    return answer


def workloads(rattle, folder, pids):
    binaries = {mode: build(folder, mode, pids) for mode in ("no", "yes")}
    if len(set(binaries.values())) != 2:
        sys.exit("the frame-pointer variants must be distinct")
    # Same test suite in both builds, including the long runs and refusals. Ignore only the harness's elapsed time.
    answers = set()
    began = time.monotonic()
    while True:
        for mode in ("no", "yes", "yes", "no"):
            result = run(pids, "AnTT frames=" + mode, [binaries[mode], "--test-threads=1"], "antt/kernels/judge")
            if b"test result: ok." not in result or not result.count(b" ... ok"):
                sys.exit("missing test result")
            answers.add(result.partition(b"finished in ")[0])
        if time.monotonic() - began >= 10:
            break
    if len(answers) != 1:
        sys.exit("different test answers")
    # The first compiler command in tests/unproved/levels.sh, on the published compiler as distributed.
    outputs = [folder / "core.rti", folder / "core.rtc"]
    command = [
        rattle,
        "interface",
        "--crate-name",
        "core",
        "--proved",
        "--library-crates",
        "core",
        "library/core/src/lib.rt",
        "--output",
        outputs[0],
        "--codegen-output",
        outputs[1],
    ]
    written = set()
    began = time.monotonic()
    while True:
        run(pids, "rattle", command, "rattle")
        written.add(tuple(hashlib.sha256(output.read_bytes()).hexdigest() for output in outputs))
        for output in outputs:
            output.unlink()
        if time.monotonic() - began >= 6 and len(pids["rattle"]) >= 2:
            break
    if len(written) != 1:
        sys.exit("compiler output changed")
    print("rattle core interface hashes", *written.pop())


def coverage(data, pids):
    symbols = data["symbols"]

    def named(i):
        return symbols[i] not in ("", samples.UNKNOWN)

    good = bool(data["series"]) and not data["dropped"]
    cost = 100 * data["cpu"] / (data["processors"] * data["seconds"])
    print("real workload recorder share of capacity (%)", cost)
    for label, processes in pids.items():
        functions = Counter()
        total = leaves = callers = both = 0
        for _, pid, _, leaf, caller, count in data["rows"]:
            if pid in processes:
                total += count
                leaves += count * named(leaf)
                callers += count * named(caller)
                both += count * (named(leaf) and named(caller))
                if named(leaf):
                    functions[symbols[leaf]] += count
        print(
            f"{label} from {len(processes)} processes, {total} samples, named leaf {leaves} ({100 * leaves / max(total, 1):.1f}%), "
            f"named caller {callers} ({100 * callers / max(total, 1):.1f}%), both {both}"
        )
        print(label, "most common named leaves", functions.most_common(5))
        good &= total > 0 and leaves > 0 and (label != "rattle" or leaves * 2 >= total)
    return good and cost < 1


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("profile as the runner user only")
    if sys.argv[1] == "--real":
        with tempfile.TemporaryDirectory() as root:
            seen = defaultdict(set)
            try:
                workloads(Path(os.environ["RUNNER_TEMP"]) / "rattle", Path(root), seen)
            finally:
                samples.main("stop")
            if not coverage(saved("real"), seen):
                sys.exit("check the cost and named coverage of the real programs before a full run")
    elif not compare(Path(sys.argv[1]).resolve()):
        sys.exit("check the answers, overhead and both known leaves before a full run")
