# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare cold proof actions. A whole sweep, not an invocation, is one observation."""

import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

# Processor minutes from run 53146121848. Split theorem time by folder.
# Give the other groups the ratio of the sums of their sampled actions.
MINUTES = {"compiler": 782, "library": 218, "other": 106.613, "contracts": 410.413, "logic": 99.149, "verdict": 355.898}
STEPS = {
    "base": ("compiler", "compiler/base/base.theorem"),
    "os": ("library", "library/os/os.theorem"),
    "small": ("other", "tests/programs/reports/reports.theorem"),
    "interfaces": ("contracts", "compiler/base/base.contracts"),
    "system": ("contracts", "library/os/os.contracts"),
    "linux": ("logic", "bazel/checked_linux_logic.logic"),
    "reports": ("verdict", "tests/programs/reports/reports.verdict"),
    "never": ("verdict", "tests/programs/reports/never/never.verdict"),
    "baseline": ("verdict", "tests/programs/reports/reports.baseline.verdict"),
}
# More expensive checks of how well the small actions predict the direction.
EXTRA = {
    "syntax": ("compiler", "compiler/syntax/syntax.theorem"),
    "core": ("contracts", "library/core/core.contracts"),
    "logic": ("logic", "bazel/checked_logic.logic"),
}
ALL = {**STEPS, **EXTRA}
# What the profile learns from. Most of what is measured isn't in here.
TRAIN = {
    "logic": ("logic", "bazel/checked_logic.logic"),
    "contracts": ("contracts", "library/std/std.contracts"),
    "theorem": ("library", "library/std/std.theorem"),
    "small": STEPS["small"],
    "reports": STEPS["reports"],
}
# The order of each sweep, which programs it compares, and how many sweeps. An arm of `paths` is one setting of one program, whose
# files N made. So the two questions have an answer each, and no difference of stamps.
PARTS = {
    "paths": ("LNEENL", {"three commits": "LN", "large pages": "NE"}, 12),
    "profile": ("ABBA", {"profile": "AB"}, 8),
}


def home(arm):
    return "N" if arm in ("L", "E") else arm


def need(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


def actions(query, wanted=ALL):
    """Read the real command and environment. Expand no missing argument by hand."""
    found = {}
    for row in query["actions"]:
        words = row.get("arguments", [])
        if "--output" not in words:
            continue
        value = words[words.index("--output") + 1]
        for name, (_, suffix) in wanted.items():
            if not value.endswith("/" + suffix):
                continue
            step = suffix.rsplit(".", 1)[-1]
            need(name not in found and row["mnemonic"] == "Rattle" + step.title(), f"bad or duplicate {name}")
            words = words[words.index(step) :]
            need(words.count("--threads") == 1 and "--no-module-files" not in words and "--trial" not in words, name)
            need(not any(w.startswith("@") or w.endswith(".params") for w in words), f"unexpanded {name}")
            env = {v["key"]: v.get("value", "") for v in row.get("environmentVariables", [])}
            found[name] = [words, env]
    need(found.keys() == wanted.keys(), f"missing actions {wanted.keys() - found.keys()}")
    return found


def check(actual, reference):
    need(actual == reference, f"mismatch {actual} vs {reference}")


def sample(argv, cwd, env, log):
    start = time.monotonic()
    with log.open("wb") as f:
        child = subprocess.Popen(argv, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT)
        # Of this child alone, or the peak would be that of the largest so far.
        _, status, used = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - start
    if child.returncode or b"this is no verdict" in log.read_bytes():
        print(log.read_text(errors="replace")[-2000:])
        raise RuntimeError(f"{argv[:2]} exited {child.returncode}")
    return dict(
        cpu=used.ru_utime + used.ru_stime,
        user=used.ru_utime,
        system=used.ru_stime,
        wall=wall,
        faults=used.ru_minflt,
        major=used.ru_majflt,
        switches=used.ru_nivcsw,
        peak_mib=used.ru_maxrss / 1024,
    )


def check_path(arm, step, log):
    """The program says which paths it took (switch.py). Without that, two equal arms could pass for two paths."""
    if arm not in ("L", "N", "E"):
        return
    path, page = "old" if arm == "L" else "new", "E" if arm == "E" else "D"
    wanted = {f"engine-pages {page}"} | ({f"engine-path cut {path}"} if step == "theorem" else set())
    said = {line for line in log.read_text(errors="replace").splitlines() if line.startswith("engine-pa")}
    need(wanted <= said, f"{arm} took another path: {said}")
    for line in said:
        need(line.endswith((f" {path}", f"-pages {page}")), f"{arm} took another path: {line}")


def outputs(args, root, fresh):
    pairs = []
    args = args.copy()
    for i, word in enumerate(args):
        if word == "--output":
            old = root / args[i + 1]
            new = fresh / old.name
            need(old.exists() and new not in [b for _, b in pairs], f"missing or duplicate {old}")
            args[i + 1] = str(new)
            pairs.append((old, new))
    need(pairs, "no output")
    return args, pairs


class Trial:
    def __init__(self, work, out, arms, wanted=ALL):
        self.work = work
        self.out = out
        homes = sorted({home(arm) for arm in arms})
        found = [actions(json.loads((work / arm / "actions.json").read_bytes()), wanted) for arm in homes]
        self.commands = found[0]
        need(all(it == found[0] for it in found), "the commands differ")

    def run(self, arm, name, tree=False, learn=None):
        """Gives its times, or with `tree` a digest of each file that it made."""
        root = self.work / home(arm) / "base/execroot/_main"
        binary = self.work / home(arm) / "rattle"
        fresh = self.work / "outputs"
        fresh.mkdir()
        original, env = self.commands[name]
        args, pairs = outputs(original, root, fresh)
        prefix = []
        if arm in ("L", "N", "E"):
            env = dict(env, ENGINE_SIDE=arm)
        if learn:
            # The counters are not atomic, so one thread on one processor has to do it all.
            env = dict(env, LLVM_PROFILE_FILE=str(learn / f"{name}-%p.profraw"))
            args[args.index("--threads") + 1] = "1"
            prefix = [shutil.which("taskset"), "-c", str(min(os.sched_getaffinity(0)))]
        old, new = pairs[0]
        if name == "linux":
            # Same copy as _checked_logic_impl, outside the timer.
            source = old.with_name("checked_logic.logic")
            subprocess.run(["cp", "-RL", str(source) + "/.", new], check=True)
            subprocess.run(["chmod", "-R", "u+w", new], check=True)
        elif args[0] == "logic":
            new.mkdir()
        log = self.work / "last.log"
        result = sample([*prefix, binary, *args], root, env, log)
        check_path(arm, args[0], log)
        if args[0] == "logic":
            need(any(new.rglob("*.oantt")), "missing modules")
            pairs = [(old / f, new / f) for f in ("begun", "libraries")]
        for before, after in pairs:
            need(after.is_file(), f"missing {after}")
            check(digest(after), digest(before))
        if tree:
            # Sidecars and modules too. No result from this folder is ever an input.
            result = {str(path.relative_to(fresh)): digest(path) for path in sorted(fresh.rglob("*")) if path.is_file()}
            need(any(".oantt" in path for path in result), f"no module files for {name}")
            write(self.out / f"{arm}-{name}.json", result)
        shutil.rmtree(fresh)
        return result

    def sweep(self, number, order, names):
        # Each action has its own ABBA. Keep the order of actions fixed for every program.
        rows = {}
        for name in names:
            runs = [self.run(arm, name) for arm in order]
            rows[name] = [r["cpu"] for r in runs]
            with (self.out / "runs.jsonl").open("a") as f:
                print(json.dumps(dict(number=number, step=name, order=order, runs=runs)), file=f)
        print(number, order, {k: [round(t, 3) for t in v] for k, v in rows.items()}, flush=True)
        return rows


def ratio(rows, names, order, pair):
    """How many percent more the second arm of the pair takes than the first."""
    first, second = (sum(rows[name][i] for name in names for i, arm in enumerate(order) if arm == which) for which in pair)
    return 100 * (second / first - 1)


def estimate(rows, order, pair):
    need(rows.keys() == STEPS.keys(), "incomplete sweep")
    for values in rows.values():
        need(len(values) == len(order) and all(t > 0 and math.isfinite(t) for t in values), "bad times")
    by_kind = {k: ratio(rows, [name for name, (kind, _) in STEPS.items() if kind == k], order, pair) for k in MINUTES}
    by_kind["total"] = sum(MINUTES[k] * v for k, v in by_kind.items()) / sum(MINUTES.values())
    return by_kind


def interval(values):
    # Student's t, two sided 95%. Round up and use the smaller degrees of freedom between entries.
    n = len(values)
    need(n >= 2, "not enough sweeps")
    critical = [
        0,
        12.707,
        4.303,
        3.183,
        2.777,
        2.571,
        2.447,
        2.365,
        2.307,
        2.263,
        2.229,
        2.202,
        2.179,
        2.161,
        2.145,
        2.132,
        2.120,
        2.110,
        2.101,
        2.094,
        2.087,
        2.080,
        2.074,
        2.069,
        2.064,
        2.060,
        2.056,
        2.052,
        2.049,
        2.046,
        2.043,
    ]
    avg = statistics.mean(values)
    variance = statistics.variance(values)
    # Include a lag-one sensitivity estimate if it increases the standard error.
    lag = sum((a - avg) * (b - avg) for a, b in zip(values, values[1:])) / (n - 1)
    width = critical[min(n - 1, 30)] * math.sqrt((variance + max(0, lag)) / n)
    return dict(n=n, mean=avg, low=avg - width, high=avg + width, sd=math.sqrt(variance))


def summary(blocks, order, pair):
    rows = [estimate(block, order, pair) for block in blocks]
    return {k: interval([v[k] for v in rows]) for k in rows[0]}


def compare_trees(trial, arms):
    """Every setting of one program has to make the same files, none more and none less."""
    for name in ALL:
        first, *others = (trial.run(arm, name, tree=True) for arm in arms)
        for arm, files in zip(arms[1:], others):
            different = sorted(path for path in first.keys() | files.keys() if first.get(path) != files.get(path))
            need(not different, f"{arms[0]} and {arm} differ in {len(different)} files of {name}: {different[:4]}")
        print(name, len(first), "files are equal in", arms, flush=True)


def startup(trial, order):
    rows = [[sample([trial.work / home(arm) / "rattle", "--version"], trial.work, {}, trial.work / "version") for _ in range(60)]
            for arm in order]
    write(trial.out / "startup.json", dict(order=order, runs=rows))


def table(out, pairs):
    """Means for each arm: what it took, its page faults and its peak, and the answers with their intervals."""
    rows = [json.loads(line) for line in (out / "runs.jsonl").read_text().splitlines()]
    lines = ["|Step|Arm|CPU s|System s|Clock s|Faults|Peak MiB|", "|---|---|---|---|---|---|---|"]
    for name in ALL:
        for arm in sorted(set(rows[0]["order"])):
            runs = [run for row in rows if row["step"] == name for which, run in zip(row["order"], row["runs"]) if which == arm]
            if runs:
                means = [statistics.mean(run[key] for run in runs) for key in ("cpu", "system", "wall", "faults")]
                peak = max(run["peak_mib"] for run in runs)
                lines.append(f"|{name}|{arm}|{means[0]:.2f}|{means[1]:.2f}|{means[2]:.2f}|{means[3]:.0f}|{peak:.0f}|")
    lines += ["", "|What|Processor time|95%|Minutes of a full run (estimated)|", "|---|---|---|---|"]
    for what, its in json.loads((out / "intervals.json").read_text()).items():
        total = its["total"]
        lines.append(
            f"|{what} ({pairs[what][0]} to {pairs[what][1]})|{total['mean']:+.2f}%|{total['low']:+.2f} to {total['high']:+.2f}%"
            f"|{total['mean'] / 100 * sum(MINUTES.values()):+.0f} of {sum(MINUTES.values()):.0f}|"
        )
    order, clock = rows[0]["order"], {}
    for row in rows:
        if row["number"] != "large":
            clock.setdefault(row["number"], {})[row["step"]] = [run["wall"] for run in row["runs"]]
    for what, pair in pairs.items():
        took = summary(list(clock.values()), order, pair)["total"]
        lines.append(f"|{what} ({pair[0]} to {pair[1]}), by the clock|{took['mean']:+.2f}%|{took['low']:+.2f} to {took['high']:+.2f}%||")
    large = json.loads((out / "large.json").read_text())
    return "\n".join([*lines, "", "Large steps, one quartet each, percent: " + json.dumps(large)])


def measure(trial, part):
    # The number of sweeps is fixed beforehand. Never stop at significance.
    order, pairs, count = PARTS[part]
    startup(trial, order)
    blocks = []
    for number in range(count):
        blocks.append(trial.sweep(number, order, STEPS))
        if number:
            result = {what: summary(blocks, order, pair) for what, pair in pairs.items()}
            write(trial.out / "intervals.json", result)
            print({what: it["total"] for what, it in result.items()}, flush=True)
    rows = trial.sweep("large", order, EXTRA)
    write(trial.out / "large.json", {what: {k: ratio(rows, [k], order, pair) for k in EXTRA} for what, pair in pairs.items()})
    text = table(trial.out, pairs)
    print(text)
    (trial.out / "summary.md").write_text(text + "\n")


def learn(work, out):
    folder = work / "counters"
    folder.mkdir()
    trial = Trial(work, out, "T", TRAIN)
    for name in TRAIN:
        took = trial.run("T", name, learn=folder)
        need(any(folder.glob(name + "-*.profraw")), f"{name} left no counters")
        print(name, took, flush=True)


if __name__ == "__main__":
    phase, path, report, *args = sys.argv[1:]
    work, out = Path(path), Path(report)
    if phase == "learn":
        learn(work, out)
    elif phase == "trees":
        compare_trees(Trial(work, out, args[0]), args[0])
    elif phase == "measure":
        measure(Trial(work, out, PARTS[args[0]][0]), args[0])
    else:
        raise ValueError(phase)
