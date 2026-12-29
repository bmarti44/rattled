#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Linux trial on the fully reached program of race_program. Measure a session between builds and during them.

Report the kernel's high-water mark for the session alone. Sample its helpers and the simultaneous sum
separately. A sample may miss a peak and the sum can count shared pages twice. Neither is the memory held
between edits. Use ordinary --incremental and --disk-cache=auto with an empty cache for each session.
"""

import contextlib
import hashlib
import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

from race_program import LIBRARY, SIZES, words

GOAL = 2 * 1024**3
TICK = 0.02
SWITCH = "note: this session has reached its limit of "


def lists(home):
    return {path: path.read_bytes()[:16] for path in home.glob(".cache/rattled/crates/*/list")}


def sha256(path):
    # Keep this driver small. On some systems the next child inherits its parent's peak memory at fork.
    result = hashlib.sha256()
    with path.open("rb") as contents:
        for block in iter(lambda: contents.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def reference(command, work, expected):
    home = work / "off"
    home.mkdir(exist_ok=True)
    env = {**os.environ, "HOME": str(home)}
    for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(key, None)
    executable = work / "program"
    previous = executable.stat() if executable.exists() else None
    with (work / "errors").open("w") as log, (work / "output").open("w") as output:
        start = time.monotonic_ns()
        with subprocess.Popen([*command, "--disk-cache=off"], cwd=work, stderr=log, stdout=output, env=env) as child:
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        wall = (time.monotonic_ns() - start) / 1e6
    cpu = (usage.ru_utime + usage.ru_stime) * 1000
    rss = usage.ru_maxrss / 1024
    log = (work / "errors").read_text()
    if output := (work / "output").read_text():
        raise ValueError(f"off printed unexpected output from the compiler\n{output}")
    if child.returncode or "this build ran" in log or "since" in log:
        raise RuntimeError(f"off exited with {child.returncode}\n{log}")
    if lists(home):
        raise ValueError("off wrote cache files")
    published = executable.stat()
    if previous and os.path.samestat(previous, published) and previous.st_ctime_ns == published.st_ctime_ns:
        raise ValueError("off left the previous program untouched")
    answer = subprocess.run([executable], capture_output=True)
    wanted = (0, expected, b"") if isinstance(expected, bytes) else (expected, b"", b"")
    actual = (answer.returncode, answer.stdout, answer.stderr)
    if actual != wanted:
        raise ValueError(f"off produced {actual}, expected {wanted}")
    return (round(wall, 1), round(cpu, 1), round(rss, 1)), log


def status(pid):
    try:
        lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    except (FileNotFoundError, ProcessLookupError):
        return {}
    return {it[0][:-1]: int(it[1]) for line in lines if len(it := line.split()) == 3 and it[2] == "kB"}


def helpers(pid):
    found = set()
    for file in Path(f"/proc/{pid}/task").glob("*/children"):
        with contextlib.suppress(FileNotFoundError, ProcessLookupError):
            found.update(map(int, file.read_text().split()))
    return found


def reply(server, start):
    seen = set()
    samples = []
    while not select.select([server.stdout], [], [], TICK)[0]:
        if time.monotonic() - start > 240:
            raise TimeoutError("no answer within four minutes")
        session = status(server.pid).get("VmRSS", 0)
        children = helpers(server.pid)
        seen.update(children)
        child = sum(status(pid).get("VmRSS", 0) for pid in children)
        samples.append((session, child, session + child))
    line = server.stdout.readline()
    elapsed = (time.monotonic() - start) * 1000
    if line != b"ok\n":
        raise ValueError(f"expected one successful build, got {line!r}")
    if select.select([server.stdout], [], [], 0.25)[0] or helpers(server.pid):
        raise ValueError("a second answer, an exit, or a helper still running after the answer")
    idle = status(server.pid)
    samples.append((idle["VmRSS"], 0, idle["VmRSS"]))
    peak = [round(max(it) / 1024, 1) for it in zip(*samples, strict=True)]
    print(
        f"answer after {elapsed:.1f} ms, saw {len(seen)} helpers, {len(samples)} samples; "
        f"peak RSS samples in MiB [session, helpers, simultaneous sum] {peak}, "
        f"session high-water mark {idle['VmHWM'] / 1024:.1f} MiB, "
        f"idle RSS {idle['VmRSS'] / 1024:.1f} MiB, anonymous {idle['RssAnon'] / 1024:.1f} MiB",
        flush=True,
    )
    return idle


def session(work, command, limit, crates, edits, oracle):
    folder = work / ("default" if limit is None else f"limit-{limit}")
    folder.mkdir()
    log = folder / "notes"
    env = {**os.environ, "HOME": str(folder)}
    for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(key, None)
    args = [*command, "--incremental", "--disk-cache=auto"]
    if limit is not None:
        args.append(f"--session-memory={limit}")
    edits(0)
    print(f"fresh session, session-memory={limit or 'default'}", flush=True)
    idle = []
    published = {}
    with log.open("w") as errors:
        start = time.monotonic()
        server = subprocess.Popen(args, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)
        try:
            for turn, (answer, diagnostics) in enumerate(oracle):
                if turn:
                    edits(turn)
                    start = time.monotonic()
                    server.stdin.write(b"\n")
                    server.stdin.flush()
                idle.append(reply(server, start))
                notes = log.read_text().splitlines(keepends=True)
                switched = [it for it in notes if it.startswith(SWITCH)]
                if len(switched) > 1 or (limit == 1 and not switched):
                    raise ValueError("wrong number of notifications of the memory limit")
                if "".join(it for it in notes if not it.startswith(SWITCH)) != diagnostics:
                    raise ValueError("the session and fresh processes gave different diagnostics")
                now = lists(folder)
                changed = sum(published.get(key) != value for key, value in now.items())
                expected = (1 if published else crates) if switched else 0
                if changed != expected or not published.keys() <= now.keys():
                    raise ValueError(f"the session wrote {changed} packages, expected {expected}")
                published = now
                result = subprocess.run([folder / "program"], check=True, capture_output=True)
                if result.stdout != answer or result.stderr:
                    raise ValueError(f"wrong program output after edit {turn}: {result!r}")
                print(f"edit {turn}, {changed} packages written, {len(now)} retained", flush=True)
            server.stdin.close()
            if server.wait(timeout=60) or server.stdout.read():
                raise ValueError("failed or extra answer at shutdown")
        finally:
            if server.poll() is None:
                server.kill()
                server.wait()
            server.stdout.close()
            print(log.read_text(), flush=True)
    print(
        f"below 2 GiB with limit {limit or 'default'}: "
        f"every idle RSS {max(it['VmRSS'] for it in idle) * 1024 < GOAL}, "
        f"session high-water mark {idle[-1]['VmHWM'] * 1024 < GOAL}",
        flush=True,
    )


def trial(work, compiler):
    lines, rounds = SIZES["3600k"]
    work.mkdir(parents=True)
    print(f"compiler SHA-256 {sha256(compiler)}, clock {time.get_clock_info('monotonic')}, sampling every {TICK}s")
    printed = Path("/proc/meminfo").read_text().splitlines()[0]
    print(f"{printed}, CPUs {os.cpu_count()}", flush=True)
    subprocess.run([sys.executable, Path(__file__).with_name("race_program.py"), work, str(lines)], check=True)
    count, path, offset, answers = json.loads((work / "input.json").read_text())
    # Python may import race_program from the source tree behind Bazel's symlinks.
    # Keep the library beside the test entry point in its runfiles.
    library = Path(__file__).absolute().parents[2] / "library"
    command = words(work, compiler, count, LIBRARY, 4, library)
    original = Path(path).read_bytes()[offset : offset + 5]

    def edit(turn):
        with open(path, "r+b") as source:
            source.seek(offset)
            source.write(str(20000 + turn).encode() if turn else original)

    # No process is running beside these references. Sessions compare on diagnostics and output, not patched bytes.
    clean = work / "clean"
    clean.mkdir()
    oracle = []
    diagnostics = ""
    for turn in range(rounds + 1):
        edit(turn)
        answer = f"{answers[turn]}\n".encode()
        timing, notes = reference(command, clean, answer)
        print(f"fresh off, edit {turn}, [wall ms, CPU ms, max MiB] {timing}", flush=True)
        diagnostics += notes
        oracle.append((answer, diagnostics))
    for limit in (None, GOAL, 1):
        session(work, command, limit, count + 1, edit, oracle)


if __name__ == "__main__":
    trial(Path(sys.argv[1]).absolute() / "session", Path(os.environ["RATTLE"]).absolute())
