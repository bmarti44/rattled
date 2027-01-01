# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Join one runner's CPU samples to its command ledgers, then rank exclusive costs across runners."""

import gzip
import json
import math
import re
import zlib
from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache

UNKNOWN = "[unknown]"
# Prefer the executing function. Use the caller only if the leaf says nothing, e.g. memcpy.
PHASES = [
    ("page faults", r"page_fault|mm_fault|pte_fault|do_user_addr_fault|do_anonymous_page|swapin_readahead"),
    ("process starts", r"execve|exec_binprm|copy_process|kernel_clone|_fork|start_thread|__libc_start"),
    ("compression", r"deflate|inflate|zstd|brotli|libz[.:_]|zlib|lzma|gzip"),
    ("allocator", r"malloc|calloc|realloc|cfree|^free$|__rust_(de)?alloc|::(de)?allocate|antt_alloc|alloc::alloc|mimalloc"),
    ("system calls", r"do_syscall|entry_syscall|__x64_sys_|__do_sys_|__se_sys_|syscall_return"),
    ("locks", r"futex|mutex|spin_lock|rwlock|lock_slowpath|pthread_cond"),
    ("kernel", r"antt_(judge|proved)|session::kernel|antt_text::door"),
    ("tactics", r"antt_tactic|::(grind|tactics|simplex|matching)::"),
    ("hashing inputs", r"sha(2|256|512)|blake3|digest::|hash_file|hash_input"),
    ("loading interfaces", r"interface|load_items|load_module|read_module|::imports::|::load_exports"),
    ("writing", r"::write|^write|vfs_write|copy_to_iter|::save|::emit|::serialize"),
    ("reading inputs", r"::read|^read|vfs_read|filemap_read|::deserialize|::decode"),
    ("linking", r"::linker|::link::|::link_|^lld::|ld\.bfd"),
    ("making proofs", r"(?:^|::)(proof_terms|statements|goals|derivation|quote|prover|known_logic|drafts|descriptions)::"),
    ("elaboration", r"antt_(elab|refiner|values|syntax|expander|session|facade|eval)|::elaborat"),
]
MATCHES = [(name, re.compile(pattern, re.I)) for name, pattern in PHASES]


@lru_cache(maxsize=100_000)
def what(function):
    return next((name for name, pattern in MATCHES if pattern.search(function)), None)


def phase(leaf, caller, program, step):
    if found := what(leaf) or what(caller):
        return found
    if program in ("ld", "ld.lld", "lld", "ld.bfd", "rust-lld"):
        return "linking"
    if program in ("gzip", "pigz", "zstd", "xz", "unzip"):
        return "compression"
    if program in ("sha256sum", "sha512sum"):
        return "hashing inputs"
    if program.startswith(("node", "gh", "Runner.")) and step.lower().startswith(("keep ", "upload ", "hand ")):
        return "upload step"
    return "unclassified" if leaf != UNKNOWN else "unknown"


def joined(data, commands, github):
    """Use the latest matching lifetime of a PID, limited to the command that saw it. A process can survive a command."""
    per_pid = defaultdict(list)
    for command in commands:
        low = command.began - data["epoch"]
        high = low + command.seconds
        for pid, began, ended, kind, output, program in command.intervals:
            per_pid[pid].append((max(low, began), min(high, ended), kind, output, program))
    for spans in per_pid.values():
        spans.sort()
    steps = sorted((a, b, name) for name, a, b in github[2] if b > a) if github else []
    symbols = data["symbols"]
    for at, pid, comm, leaf, caller, count in data["rows"]:
        stamp = at + data["epoch"]
        i = bisect_right(steps, (stamp, float("inf"))) - 1
        step = steps[i][2] if i >= 0 and stamp < steps[i][1] else UNKNOWN
        kind, output, program = "outside ledger", "", comm
        if spans := per_pid.get(pid):
            i = bisect_right(spans, (at, float("inf"))) - 1
            if i >= 0 and at <= spans[i][1]:
                kind, output, program = spans[i][2:]
        function = symbols[leaf]
        part = phase(function, symbols[caller], program, step)
        yield (step, kind, output, program, part, function), count


def profile(file, commands, github):
    with gzip.open(file) as stream:
        data = json.load(stream)
    if data["version"] != 1 or not 0 < data["rate"] < math.inf:
        raise ValueError("unknown sample format")
    if github and "began" in data and not github[0] - 10 <= data["began"] + data["epoch"] <= github[1] + 10:
        raise ValueError("samples outside this job, possibly from an earlier attempt")
    for key in ("counts", "waits"):
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in data[key].values()):
            raise ValueError("invalid machine counters")
    for key in ("seconds", "processors", "cpu", "dropped", "looks"):
        if not 0 <= data[key] < math.inf:
            raise ValueError("invalid sample totals")
    busy, idle, disk, stolen, system = (sum(column) for column in list(zip(*data["series"]))[1:])
    tally = Counter()
    for key, count in joined(data, commands, github):
        tally[key] += count
    # A sample represents 1/rate seconds. Never invent names for lost samples or charge more than the kernel measured.
    total = sum(tally.values())
    scale = min(1 / data["rate"], busy / total) if total else 0
    rows = [[*key, round(count * scale, 6)] for key, count in tally.items()]
    missing = max(0, busy - total * scale)
    if missing:
        rows.append([UNKNOWN, "missed", "", UNKNOWN, "unknown", UNKNOWN, missing])
    return {
        **{key: data[key] for key in ("status", "seconds", "processors", "looks", "dropped", "counts", "waits", "cpu")},
        "busy": busy,
        "idle": idle,
        "disk": disk,
        "stolen": stolen,
        "system": system,
        "missed": missing,
        "rows": rows,
    }


def collect(folders, jobs, github, problems, called):
    found = {}
    for folder in folders:
        for file in sorted(folder.glob("costs-samples*.json.gz")):
            name = called(folder.name)
            try:
                if name in found:
                    raise ValueError("second sample file for this job")
                found[name] = profile(file, jobs.get(name, []), github.get(name))
            except (
                OSError,
                EOFError,
                ValueError,
                TypeError,
                AttributeError,
                IndexError,
                KeyError,
                OverflowError,
                zlib.error,
            ) as error:
                problems.append(f"{folder.name}/{file.name} is no use: {str(error)[:100]}")
    phases, functions, counts, waits = Counter(), Counter(), Counter(), Counter()
    for data in found.values():
        counts.update(data["counts"])
        waits.update(data["waits"])
        for *_, part, function, seconds in data["rows"]:
            phases[part] += seconds
            if function != UNKNOWN:
                functions[function] += seconds
    return {
        "columns": ["step", "kind", "output", "program", "phase", "function", "seconds"],
        "missing": sorted(github.keys() - found.keys()) if found else [],
        "jobs": found,
        "functions": dict(functions.most_common()),
        "phases": dict(phases.most_common()),
        "counts": counts,
        "waits": waits,
    }


def inside(jobs):
    """Keep the tests that run a compiler separate from the ordinary steps of that compiler."""
    groups = defaultdict(Counter)
    for job, data in jobs.items():
        for _, kind, output, program, part, _, seconds in data["rows"]:
            if kind in ("RattleContracts", "RattleLogic", "RattleVerdict", "RattleTheorem"):
                group = kind
            elif kind == "TestRunner" and (output == "//tests/programs:variants_test" or output.startswith("//tests/verdict:")):
                group = output
            elif program.startswith("Runner."):
                group = "GitHub runner"
            elif job.startswith("antt / tests ("):
                group = "AnTT tests"
            else:
                continue
            groups[group][part] += seconds
    if not groups:
        return []
    lines = ["| Work | Sampled processor minutes | Three largest phases, minutes |", "|---|---:|---|"]
    for group, parts in sorted(groups.items(), key=lambda it: -sum(it[1].values()))[:16]:
        short = ", ".join(f"{name} {seconds / 60:.1f}" for name, seconds in parts.most_common(3))
        lines.append(f"| `{group.replace('|', '/')}` | {sum(parts.values()) / 60:.1f} | {short} |")
    return [*lines, ""]


def page(report):
    jobs = report["jobs"]
    if not jobs:
        return []
    room = sum(it["seconds"] * it["processors"] for it in jobs.values())
    spent = sum(it["cpu"] for it in jobs.values())
    busy = sum(it["busy"] for it in jobs.values())
    idle, disk, stolen, system = (sum(it[key] for it in jobs.values()) / 60 for key in ("idle", "disk", "stolen", "system"))
    sampled = sum(it["status"] == "perf" for it in jobs.values())
    named = sum(report["functions"].values())
    counts, waits = report["counts"], report["waits"]
    lines = [
        "### Processor samples",
        "",
        f"From {len(jobs)} jobs between checkout and the last measurement, including work outside the command ledgers.",
        f"Linux measured {busy / 60:.1f} busy processor minutes. Named functions cover an estimated {named / 60:.1f}.",
        f"System time accounted for {system:.1f} of the busy minutes. Linux also counted {idle:.1f} idle,"
        f" {disk:.1f} waiting for I/O and {stolen:.1f} taken by the host.",
        f"Perf completed in {sampled} jobs. The recorder and its children used {spent:.1f} processor seconds"
        f" ({100 * spent / max(1, room):.3f}% of monitored capacity).",
    ]
    if sampled < len(jobs) or any(row["dropped"] for row in jobs.values()):
        lines.append("Coverage is incomplete. See each job's status and dropped samples in costs.json.")
    if report["missing"]:
        lines.append("No sample file for " + ", ".join(report["missing"]) + ".")
    if spent >= room / 100:
        lines.append("**The recorder reached or exceeded 1% of capacity.**")
    if "pgfault" in counts:
        lines += [
            "",
            f"Linux counted {counts['pgfault']:,} page faults ({counts.get('pgmajfault', 0):,} major)"
            f" and {counts.get('processes', 0):,} thread or process starts.",
        ]
    stalls = [
        f"{name} {counts[key] / 60:.1f}"
        for key, name in (("memory_some", "memory"), ("io_some", "I/O"), ("cpu_some", "CPU"))
        if key in counts
    ]
    if stalls:
        lines.append("Minutes with a task stalled, summed across jobs and possibly overlapping, were " + ", ".join(stalls) + ".")
    if waits:
        lines.append(f"Futex waits appeared in {waits.get('futex', 0):,} of {sum(waits.values()):,} thread observations.")
    parts = [f"{name} {seconds / 60:.1f}" for name, seconds in report["phases"].items()]
    lines += ["", "Estimated processor minutes by phase from symbols, callers and program names", "", ", ".join(parts), ""]
    lines += inside(jobs)
    if report["functions"]:
        lines += [
            "### 40 costliest functions by own time",
            "",
            "| Function | Estimated processor minutes |",
            "|---|---:|",
            *(
                f"| `{name.replace('|', '/').replace('`', '?')}` | {seconds / 60:.2f} |"
                for name, seconds in list(report["functions"].items())[:40]
            ),
            "",
        ]
    else:
        lines += ["No function names were observed. The program counts alone cannot rank functions.", ""]
    return lines
