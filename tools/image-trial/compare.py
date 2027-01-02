# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare cold proof actions. A whole sweep, not an invocation, is one observation."""

import hashlib
import json
import math
import resource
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


def actions(query):
    """Read the real command and environment. Expand no missing argument by hand."""
    found = {}
    for row in query["actions"]:
        words = row.get("arguments", [])
        if "--output" not in words:
            continue
        value = words[words.index("--output") + 1]
        for name, (_, suffix) in ALL.items():
            if not value.endswith("/" + suffix):
                continue
            step = suffix.rsplit(".", 1)[-1]
            need(name not in found and row["mnemonic"] == "Rattle" + step.title(), f"bad or duplicate {name}")
            words = words[words.index(step) :]
            need(words.count("--threads") == 1 and "--no-module-files" not in words and "--trial" not in words, name)
            need(not any(w.startswith("@") or w.endswith(".params") for w in words), f"unexpanded {name}")
            env = {v["key"]: v.get("value", "") for v in row.get("environmentVariables", [])}
            found[name] = [words, env]
    need(found.keys() == ALL.keys(), f"missing actions {ALL.keys() - found.keys()}")
    return found


def check(actual, reference):
    need(actual == reference, f"mismatch {actual} vs {reference}")


def sample(argv, cwd, env, log):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    with log.open("wb") as f:
        result = subprocess.run(argv, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT)
    wall = time.monotonic() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    user = after.ru_utime - before.ru_utime
    system = after.ru_stime - before.ru_stime
    if result.returncode or b"this is no verdict" in log.read_bytes():
        print(log.read_text(errors="replace")[-2000:])
        raise RuntimeError(f"{argv[:2]} exited {result.returncode}")
    return dict(
        cpu=user + system,
        user=user,
        system=system,
        wall=wall,
        faults=after.ru_minflt - before.ru_minflt,
        major=after.ru_majflt - before.ru_majflt,
        switches=after.ru_nivcsw - before.ru_nivcsw,
    )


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
    def __init__(self, work, out, arms):
        self.work = work
        self.out = out
        self.arms = arms
        self.commands = actions(json.loads((work / "A/actions.json").read_bytes()))
        for arm in arms:
            need(actions(json.loads((work / arm / "actions.json").read_bytes())) == self.commands, f"commands differ in {arm}")
        write(out / "commands.json", {name: cmd for name, (cmd, _) in self.commands.items()})

    def run(self, arm, name, check_tree=False, prefix=()):
        root = self.work / arm / "base/execroot/_main"
        binary = self.work / arm / "rattle"
        fresh = self.work / ("profile-outputs" if prefix else "outputs")
        fresh.mkdir()
        original, env = self.commands[name]
        args, pairs = outputs(original, root, fresh)
        old, new = pairs[0]
        if name == "linux":
            # Same copy as _checked_logic_impl, outside the timer.
            source = old.with_name("checked_logic.logic")
            subprocess.run(["cp", "-RL", str(source) + "/.", new], check=True)
            subprocess.run(["chmod", "-R", "u+w", new], check=True)
        elif name == "logic":
            new.mkdir()
        result = sample([*prefix, binary, *args], root, env, self.work / "last.log")
        if args[0] == "logic":
            need(any(new.rglob("*.oantt")), "missing modules")
            pairs = [(old / f, new / f) for f in ("begun", "libraries")]
        for before, after in pairs:
            need(after.is_file(), f"missing {after}")
            check(digest(after), digest(before))
        if check_tree:
            # Catch sidecars and modules too. No result from this directory is ever an input.
            files = {}
            for path in sorted(fresh.rglob("*")):
                if path.is_file():
                    rel = str(path.relative_to(fresh))
                    files[rel] = digest(path)
                    check(files[rel], digest(old.parent / rel))
            need(any(".oantt" in x for x in files), f"no module files for {name}")
            write(self.out / f"{arm}-{name}.json", files)
        shutil.rmtree(fresh)
        return result

    def sweep(self, group, number, order, names):
        # Each action has its own ABBA. Keep the order of actions fixed for every image.
        rows = {}
        for name in names:
            runs = [self.run(arm, name) for arm in order]
            rows[name] = [r["cpu"] for r in runs]
            with (self.out / "runs.jsonl").open("a") as f:
                print(json.dumps(dict(group=group, number=number, step=name, order=order, runs=runs)), file=f)
        print(group, number, order, {k: [round(t, 3) for t in v] for k, v in rows.items()}, flush=True)
        return rows


def ratio(rows, names, inner=(1, 2)):
    def pair(ids):
        return sum(rows[name][i] for name in names for i in ids)

    n = len(next(iter(rows.values())))
    return 100 * (pair(inner) / pair((0, n - 1)) - 1)


def estimate(rows, inner=(1, 2)):
    need(rows.keys() == STEPS.keys(), "incomplete sweep")
    for values in rows.values():
        need(len(values) == len(next(iter(rows.values()))) and all(t > 0 and math.isfinite(t) for t in values), "bad times")
    by_kind = {k: ratio(rows, [name for name, (kind, _) in STEPS.items() if kind == k], inner) for k in MINUTES}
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


def summary(blocks):
    rows = [estimate(block) for block in blocks]
    return {k: interval([v[k] for v in rows]) for k in rows[0]}


def noise(blocks):
    # Also extract A/A quartets in chronological order from successive outer pairs.
    result = []
    for first, second in zip(blocks[::2], blocks[1::2]):
        result.append({key: [v[0], v[-1], second[key][0], second[key][-1]] for key, v in first.items()})
    return result


def startup(trial, order):
    for i, arm in enumerate(order):
        binary = trial.work / arm / "rattle"
        subprocess.run([binary, "--version"], check=True)
        rows = [sample([binary, "--version"], trial.work, {}, trial.work / "version") for _ in range(60)]
        write(trial.out / f"startup-{i}-{arm}.json", rows)


def measure(trial):
    startup(trial, "ADDA")
    for arm in "AD":
        for name in STEPS:
            trial.run(arm, name, True)
    controls = [trial.sweep("control", i, "AAAA", STEPS) for i in range(3)]
    write(trial.out / "control.json", summary(controls))
    print("A/A", summary(controls)["total"], flush=True)
    # Fix the count before looking at the difference. Reserve time for the larger controls and the upload.
    rows = [json.loads(line) for line in (trial.out / "runs.jsonl").read_text().splitlines()]
    duration = sum(r["wall"] for row in rows for r in row["runs"]) / 3
    seconds = 10200 - (time.time() - int((trial.work / "started").read_text()))
    count = min(24, max(4, int(seconds / (duration * 1.12))))
    order = "ADDA"
    print("fixed sweeps", count, "estimated s each", duration, flush=True)
    (trial.out / "count").write_text(str(count) + "\n")
    blocks = []
    for i in range(count):
        blocks.append(trial.sweep("paired", i, order, STEPS))
        if i >= 1:
            result = dict(done=i + 1, planned=count, paired=summary(blocks))
            if i >= 3:
                result["outer_noise"] = summary(noise(blocks))
            write(trial.out / "intervals.json", result)
            print(result["paired"]["total"], flush=True)
    rows = trial.sweep("large", 0, order, EXTRA)
    write(trial.out / "large.json", {k: ratio(rows, [k]) for k in EXTRA})


if __name__ == "__main__":
    measure(Trial(Path(sys.argv[1]), Path(sys.argv[2]), "AD"))
