#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""A focused trial, separate from the release workload. Compare paths of one compiler on identical text.

Use --test_output=all. Each sample starts a new compiler. The edit changes the first module of the last crate,
which is reachable even when main uses a tenth of the modules. Each answer is also computed in Python.
"""

import hashlib
import os
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

SIZES = {"100k": (5, 7), "1m": (50, 5), "3600k": (180, 3)}
FUNCTIONS = 38
MODULES = 40


def module(seed):
    text, calls, answer = [], [], 0
    for i in range(FUNCTIONS):
        n = 2 + (seed * 37 + 131 * i) % 1024
        a = 1 + (seed * 29 + i) % 43
        b = 5 + (seed + i * 23) % 57
        text.append(f"""pub fn work{i}(n: u64) -> u64 {{
    let values: [u64; 4] = [n, {a}, {b}, n % 7];
    let mut value = n;
    let mut j = 0usize;
    while j < 4 {{
        let it = values[j];
        let pick = crate::pick(n, it, value % 2 == 1);
        value += if it > 8 {{ pick }} else {{ it }};
        j += 1;
    }}
    value % 997
}}
""")
        calls.append(f"    total += work{i}({n});\n")
        value = n
        for item in [n, a, b, n % 7]:
            value += n if item > 8 and value % 2 else item
        answer += value % 997
    text.extend(["pub fn part() -> u64 {\n    let mut total = 0u64;\n", *calls, "    total\n}\n"])
    return "".join(text), answer


def prepare(work, count, every):
    crates, lines, answer = [], 0, 0
    for i in range(count):
        folder = work / f"p{i}"
        folder.mkdir()
        calls = []
        for j in range(MODULES):
            text, part = module(i * MODULES + j)
            if i == count - 1 and j == 0:
                text = text.replace("    total\n}", "    total + 10000\n}")
            (folder / f"m{j}.rt").write_text(text)
            lines += text.count("\n")
            if j % every == 0:
                calls.append(f"    total += m{j}::part();\n")
                answer += part
        root = "#![allow(unproved_code)]\n" + "".join(f"mod m{j};\n" for j in range(MODULES))
        root += "fn pick<T: Copy>(a: T, b: T, first: bool) -> T { if first { a } else { b } }\n"
        root += "pub fn sum() -> u64 {\n    let mut total = 0u64;\n" + "".join(calls) + "    total\n}\n"
        (folder / "lib.rt").write_text(root)
        lines += root.count("\n")
        crates.append(f"p{i}=p{i}/lib.rt,core")
    main = "#![allow(unproved_code)]\nfn main() -> u8 {\n    let mut total = 0u64;\n"
    main += "".join(f"    total += p{i}::sum();\n" for i in range(count)) + "    (total % 239) as u8\n}\n"
    (work / "main.rt").write_text(main)
    crates.append("app=main.rt,core," + ",".join(f"p{i}" for i in range(count)))
    print(f"{lines + main.count(chr(10)):,} lines, {count} source crates plus app, {100 // every}% used", flush=True)
    return crates, answer, work / f"p{count - 1}/m0.rt"


def lists(home):
    return {path: path.read_bytes()[:16] for path in home.glob(".cache/rattled/crates/*/list")}


def sha256(path):
    # Keep this driver small. On some systems the next child inherits its parent's peak memory at fork.
    result = hashlib.sha256()
    with path.open("rb") as contents:
        for block in iter(lambda: contents.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def run(command, work, mode, expected, writes, *, tally=False):
    home = work / mode
    home.mkdir(exist_ok=True)
    setting = {"joined": "1", "selected": "selected"}.get(mode, "0")
    env = {**os.environ, "HOME": str(home), "RATTLE_TRIAL_JOINED_MIR": setting, "RATTLE_TRIAL_TALLY": str(int(tally))}
    for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(key, None)
    before = lists(home)
    executable = work / "program"
    previous = executable.stat() if executable.exists() else None
    option = mode if mode in ("off", "auto") else "on"
    with (work / "errors").open("w") as log, (work / "output").open("w") as output:
        start = time.monotonic_ns()
        with subprocess.Popen([*command, f"--disk-cache={option}"], cwd=work, stderr=log, stdout=output, env=env) as child:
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
    if writes:
        ext = "rtb" if mode in ("joined", "selected") else "rts"
        if not all(path.with_name(f"{stem.decode()}.{ext}").is_file() for path, stem in after.items()):
            raise ValueError(f"{mode} did not keep its {ext} files")
    published = executable.stat()
    if previous and os.path.samestat(previous, published) and previous.st_ctime_ns == published.st_ctime_ns:
        raise ValueError(f"{mode} left the previous program untouched")
    answer = subprocess.run([executable], capture_output=True)
    wanted = (0, expected, b"") if isinstance(expected, bytes) else (expected, b"", b"")
    actual = (answer.returncode, answer.stdout, answer.stderr)
    if actual != wanted:
        raise ValueError(f"{mode} produced {actual}, expected {wanted}")
    return (round(wall, 1), round(cpu, 1), round(rss, 1)), (sha256(executable), log)


def trial(work, count, rounds, every, compiler, core):
    work.mkdir(parents=True)
    crates, answer, path = prepare(work, count, every)
    command = [compiler, "build", "--unproved", "--threads", "4", "--crate-name", "app", "--output", "program", f"core={core}.rti"]
    command.extend(crates)
    samples = defaultdict(list)
    text = path.read_text()
    expected = (answer + 10000) % 239
    oracle = None

    def build(kind, mode, writes):
        timing, result = run(command, work, mode, expected, writes)
        samples[kind, mode].append(timing)
        if oracle is not None and mode != "separate" and result != oracle:
            raise ValueError(f"{mode} changed the program bytes or diagnostics compared with off")
        return result

    oracle = build("first", "off", 0)
    build("first", "auto", 0)
    modes = ["separate", "joined", "selected"]
    for mode in modes:
        build("first", mode, count + 1)
    for turn in range(rounds):
        for mode in modes:
            build("hit", mode, 0)
        edit = 10001 + turn
        expected = (answer + edit) % 239
        path.write_text(text.replace("total + 10000", f"total + {edit}"))
        oracle = None
        oracle = build("edit", "off", 0)
        for mode in reversed(modes):
            build("edit", mode, 1)
        modes.append(modes.pop(0))
    for (kind, mode), values in samples.items():
        medians = [statistics.median(series) for series in zip(*values, strict=True)]
        print(f"{kind} {mode} (wall ms, CPU ms, max MiB) medians {medians}, samples {values}", flush=True)
    # Report reachability separately. Every timed sample above must match the oracle's diagnostics too.
    _, (digest, notes) = run(command, work, "selected", expected, 0, tally=True)
    if digest != oracle[0] or "trial selected" not in notes:
        raise ValueError(f"the separate instrumented run disagrees with the ordinary one\n{notes}")
    print(notes, flush=True)


if __name__ == "__main__":
    compiler = Path(os.environ["RATTLE"]).absolute()
    core = Path(__file__).absolute().parents[2] / "library/core/core"
    print(f"compiler SHA-256 {sha256(compiler)}", flush=True)
    for every in (1, 10):
        trial(Path(sys.argv[1]).absolute() / str(every), *SIZES[sys.argv[-1]], every, compiler, core)
