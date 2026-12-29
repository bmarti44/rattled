#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Measure fresh processes on the program and edit at ab4d317998. Each answer also has a Python oracle."""

import contextlib
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

from race_program import LIBRARY, SIZES, words

PROGRAM = Path(__file__).with_name("race_program.py")
LIBRARY_FOLDER = Path(__file__).absolute().parents[2] / "library"


def lists(home):
    return {path: path.read_bytes()[:16] for path in home.glob(".cache/rattled/crates/*/list")}


def sha256(path):
    # Keep this driver small. On some systems the next child inherits its parent's peak memory at fork.
    result = hashlib.sha256()
    with path.open("rb") as contents:
        for block in iter(lambda: contents.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def run(command, work, mode, expected, writes):
    home = work / mode
    home.mkdir(exist_ok=True)
    env = {**os.environ, "HOME": str(home)}
    for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(key, None)
    before = lists(home)
    executable = work / "program"
    previous = executable.stat() if executable.exists() else None
    with (work / "errors").open("w") as log, (work / "output").open("w") as output:
        start = time.monotonic_ns()
        with subprocess.Popen([*command, f"--disk-cache={mode}"], cwd=work, stderr=log, stdout=output, env=env) as child:
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        wall = (time.monotonic_ns() - start) / 1e6
    cpu = (usage.ru_utime + usage.ru_stime) * 1000
    rss = usage.ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)
    log = (work / "errors").read_text()
    if output := (work / "output").read_text():
        raise ValueError(f"{mode} printed unexpected output from the compiler\n{output}")
    if child.returncode or "this build ran" in log or "since" in log:
        raise RuntimeError(f"{mode} exited with {child.returncode}\n{log}")
    after = lists(home)
    changed = sum(before.get(path) != stem for path, stem in after.items())
    if changed != writes or not before.keys() <= after.keys():
        raise ValueError(f"{mode} wrote {changed} crates, expected {writes}")
    if writes and not all(path.with_name(f"{stem.decode()}.rtb").is_file() for path, stem in after.items()):
        raise ValueError(f"{mode} did not keep its .rtb files")
    published = executable.stat()
    if previous and os.path.samestat(previous, published) and previous.st_ctime_ns == published.st_ctime_ns:
        raise ValueError(f"{mode} left the previous program untouched")
    answer = subprocess.run([executable], capture_output=True)
    wanted = (0, expected, b"") if isinstance(expected, bytes) else (expected, b"", b"")
    actual = (answer.returncode, answer.stdout, answer.stderr)
    if actual != wanted:
        raise ValueError(f"{mode} produced {actual}, expected {wanted}")
    return (round(wall, 1), round(cpu, 1), round(rss, 1)), (sha256(executable), log)


def trial(work, compiler, lines, rounds, sparse):
    work.mkdir(parents=True)
    subprocess.run([sys.executable, PROGRAM, work, str(lines), str(int(sparse))], check=True)
    count, path, offset, answers = json.loads((work / "input.json").read_text())
    command = words(work, compiler, count, LIBRARY, 4, LIBRARY_FOLDER)
    samples, ratios = defaultdict(list), defaultdict(list)
    modes = ["off", "on"]

    def measure(kind, mode, expected, writes):
        timing, result = run(command, work, mode, f"{expected}\n".encode(), writes)
        if turn:
            samples[kind, mode].append(timing)
        if results.setdefault("oracle", result) != result:
            raise ValueError(f"{kind} {mode} disagrees with another joined build on bytes or diagnostics")
        return timing

    for turn in range(rounds + 1):  # Discard one warmup, including explicit checks of auto.
        order = modes if turn else ["off", "auto", "on"]
        cached = [mode for mode in order if mode not in ("off", "auto")]
        for mode in cached:
            if (work / mode).exists():
                shutil.rmtree(work / mode)
        results = {}
        cold = {mode: measure("first", mode, answers[turn], count + 1 if mode in cached else 0) for mode in order}
        for mode in reversed(cached):
            measure("warm", mode, answers[turn], 0)
        with open(path, "r+b") as text:
            text.seek(offset)
            text.write(str(20001 + turn).encode())
        results = {}
        edited = {mode: measure("edit", mode, answers[turn + 1], int(mode in cached)) for mode in reversed(order)}
        if turn:
            for kind, group in (("first", cold), ("edit", edited)):
                for mode in cached:
                    ratios[kind, mode].append(group[mode][0] / group["off"][0])
            modes.append(modes.pop(0))
        print(f"turn {turn} first {cold}, edit {edited}", flush=True)
    for (kind, mode), values in samples.items():
        medians = [statistics.median(series) for series in zip(*values, strict=True)]
        print(f"{kind} {mode} (wall ms, CPU ms, max MiB) medians {medians}, samples {values}", flush=True)
    for (kind, mode), values in ratios.items():
        print(
            f"paired wall ratio {kind} {mode}/off median {statistics.median(values):.4f}, "
            f"samples {[round(it, 4) for it in values]}",
            flush=True,
        )
    expected = f"{answers[rounds + 1]}\n".encode()
    # An untimed repeat asks for every note, and requires exact agreement.
    _, oracle = run([*command, "--notes"], work, "off", expected, 0)
    _, on = run([*command, "--notes"], work, "on", expected, 0)
    if on != oracle or on[0] != results["oracle"][0]:
        raise ValueError("--notes disagrees on diagnostics or changes the program")


def memory(pid):
    try:
        return int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1024**2
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return 0


def session(command, work, env):
    peak = [0.0, 0.0, 0.0]
    samples = 0
    until = time.monotonic() + 360
    with subprocess.Popen(
        command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as child:
        while child.poll() is None:
            if time.monotonic() > until:
                child.kill()
                raise RuntimeError("session ran past the limit")
            helpers = set()
            for children in Path(f"/proc/{child.pid}/task").glob("*/children"):
                with contextlib.suppress(ProcessLookupError, FileNotFoundError):
                    helpers.update(children.read_text().split())
            parent = memory(child.pid)
            other = sum(memory(pid) for pid in helpers)
            peak = list(map(max, peak, [parent, other, parent + other]))
            samples += 1
            time.sleep(0.02)
        out, err = child.communicate()
        print(f"RSS sample maxima in MiB {peak} from {samples} samples", flush=True)
        return subprocess.CompletedProcess(command, child.returncode, out, err)


def from_save(work, compiler, lines, rounds, drafts):
    work.mkdir(parents=True)
    subprocess.run([sys.executable, PROGRAM, work, str(lines)], check=True)
    count, path, offset, answers = json.loads((work / "input.json").read_text())
    command = words(work, compiler, count, LIBRARY, 4, LIBRARY_FOLDER)
    home = work / "on"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}
    for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(key, None)
    original = f"{answers[0]}\n".encode()
    fresh, oracle = run(command, work, "off", original, 0)
    env.pop("RATTLE_TRIAL_DRAFTS", None)
    if drafts:
        env["RATTLE_TRIAL_DRAFTS"] = "yes"
    print(f"trial drafts {drafts}", flush=True)
    start = time.monotonic_ns()
    result = session(
        [*command, "--incremental", "--disk-cache=on", "--session-memory=8589934592"],
        work,
        env,
    )
    saving = (time.monotonic_ns() - start) / 1e6
    # Closing stdin after the first reply waits for the save, which can print one progress note.
    progress = "note: this session is still writing its crates to the disk\n"
    notes = result.stderr.decode()
    if notes.endswith(progress):
        print(progress, end="", flush=True)
    if result.returncode or result.stdout != b"ok\n" or notes not in (oracle[1], oracle[1] + progress):
        raise ValueError(f"session did not finish cleanly: {result!r}")
    program = subprocess.run([work / "program"], capture_output=True)
    if program.returncode or program.stdout != original or program.stderr:
        raise ValueError(f"session gave a different answer: {program!r}")
    if len(lists(home)) != count + 1:
        raise ValueError(f"the saver published {len(lists(home))} of {count + 1} sources")
    print(f"new off [wall ms, CPU ms, max MiB] {fresh}, session and save {saving:.1f} ms", flush=True)
    for turn in range(rounds + 1):
        if turn:
            with open(path, "r+b") as text:
                text.seek(offset)
                text.write(str(20000 + turn).encode())
        expected = f"{answers[turn]}\n".encode()
        timings, results = {}, {}
        for mode in ["on", "off"] if turn % 2 == 0 else ["off", "on"]:
            timings[mode], results[mode] = run(command, work, mode, expected, int(turn > 0 and mode == "on"))
        if results["off"] != results["on"]:
            raise ValueError(f"after save, edit {turn} changed program bytes or diagnostics")
        print(f"after save, edit {turn}, [wall ms, CPU ms, max MiB] {timings}", flush=True)


if __name__ == "__main__":
    compiler = Path(os.environ["RATTLE"]).absolute()
    print(f"compiler SHA-256 {sha256(compiler)}, clock {time.get_clock_info('monotonic')}", flush=True)
    if Path("/proc/cpuinfo").exists():
        model = [line for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")]
        print(f"CPU {model[:1]}, {os.cpu_count()} logical processors", flush=True)
    destination = Path(sys.argv[1]).absolute()
    size = SIZES[sys.argv[-1]]
    if sys.argv[-2] == "saved":
        for drafts in (False, True, True, False):
            work = destination / "saved"
            from_save(work, compiler, *size, drafts)
            shutil.rmtree(work)
    else:
        for sparse in (False, True):
            trial(destination / str(sparse), compiler, *size, sparse)
