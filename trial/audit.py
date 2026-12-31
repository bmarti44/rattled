# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What the runs for time have to show, and what may be claimed from them."""
import hashlib
import json
import math
import os
import re
import signal
import subprocess
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
TERMS = "//compiler/proving/proof-terms:proof_terms"
SIMPLE = "//compiler/backend/codegen/optimizing/passes/simplify:simplify"
TARGETS = (TERMS, SIMPLE)  # whose generation is measured
SMALL = "//tests/programs/later/delays:delays"  # a crate whose theorem takes two seconds, to try the stop on
ORDER = "ABBAABBA"
CUT = "the trial stops before the check of antt\n"
STOPPED = 86  # the status of its own that cut.patch gives
BEFORE = "load resolve check mir typed assemble files read merge inputs".split()  # what a theorem step says before it generates


def need(ok, message):
    if not ok:
        raise ValueError(message)


def one(items, name):
    values = list(items)
    need(len(values) == 1, (name, len(values)))
    return values[0]


def read(file):
    return json.loads(file.read_text())


def write(file, data):
    file.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def file_hash(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def different(a, b):
    return sorted(name for name in a.keys() | b.keys() if a.get(name) != b.get(name))


def manifest(tree):
    """Every source file of a private copy. Bazel's links and rattle/build aren't sources."""
    found = {}
    for folder, below, names in os.walk(tree):
        at = Path(folder).relative_to(tree)
        if at == Path("rattle"):
            below[:] = [name for name in below if name != "build" and not name.startswith("bazel-")]
        for name in sorted(names + below):
            path = Path(folder, name)
            if path.is_symlink():
                if not (at == Path("rattle") and name.startswith("bazel-")):
                    found[str(at / name)] = "link " + os.readlink(path)
            elif path.is_file():
                found[str(at / name)] = file_hash(path)
    need(found, ("no sources", str(tree)))
    return found


def stem(label):
    return label[2:].replace(":", "/")


class Late(Exception):
    """The time for measuring is over."""


def stop(child):
    for number, patience in ((signal.SIGTERM, 60), (signal.SIGKILL, 10)):
        try:
            os.killpg(child.pid, number)
            child.wait(timeout=patience)
            return
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue


def marks(log, crate):
    """The phases that a theorem step has finished, in order, and how many seconds each took."""
    return [(name, int(micros)/1e6) for name, micros in re.findall(rf"(?m)^rattle-time-v1 {crate} theorem\.(\w+) (\d+)$", log)]


def stopped(code, log, crate):
    """The run got to cut.patch's place and no further: only that writes this line and gives this status, right before the check."""
    said = marks(log, crate)
    need(code == STOPPED and log.count(CUT) == 1 and log.endswith(CUT), ("it didn't end at the stop", code, log[-600:]))
    need([name for name, _ in said] == BEFORE and "antt-time-v1" not in log and "error" not in log, ("it did more or less than it should", log[-600:]))
    return sum(seconds for _, seconds in said)


def finished(code, log, crate):
    """The same step without the stop goes on from there: AnTT checks, and only then the generating phase ends."""
    names = [name for name, _ in marks(log, crate)]
    need(code == 0 and CUT not in log and names == [*BEFORE, "prove", "finish"], ("the whole step didn't pass", code, log[-600:]))
    check = [found.start() for found in re.finditer(r"(?m)^antt-time-v1 \d+ check ", log)]
    need(len(check) == 1 and log.index("theorem.inputs") < check[0] < log.index("theorem.prove"), "the check isn't where the stop has to be")


def command_of(step, program, target):
    """The step as Bazel started it in trial 446, by another compiler and with another output. Nothing else of it changes."""
    args, env = list(step["args"]), step["env"]
    need(set(env) == {"GLIBC_TUNABLES", "RATTLED_PROOF_TIMES"} and env["RATTLED_PROOF_TIMES"] == "1", "unknown environment")
    at = args.index("--output")+1
    need(args.count("--output") == 1 and sum(args[at] in word for word in args) == 1, "the output isn't named just once")
    args[0], args[at] = str(program), str(target)
    return args, dict(env, PATH="/usr/bin:/bin", LC_ALL="C")


def inputs_of(step):
    """Every path that the step names, but for its program and its output."""
    args, at = step["args"], step["args"].index("--output")+1
    words = [word.rpartition("=")[2] for i, word in enumerate(args) if i not in (0, at)]
    return sorted({word for word in words if "/" in word})


def judge(values, order=ORDER):
    """Each neighbouring A and B are a pair. A size counts only if all four agree, and their mean exceeds three standard errors."""
    need(len(values) == len(order) == 8 and all(math.isfinite(v) and v > 0 for v in values), "a run is missing")
    pairs = []
    for i in range(0, 8, 2):
        need({order[i], order[i+1]} == {"A", "B"}, "no pair")
        pairs.append((values[i]-values[i+1])*(1 if order[i] == "A" else -1))
    middle, error = mean(pairs), stdev(pairs)/2
    result = "not resolved"
    if abs(middle) > 3*error and (min(pairs) > 0 or max(pairs) < 0):
        result = "less in B" if middle > 0 else "more in B"
    of = {arm: mean(v for v, own in zip(values, order) if own == arm) for arm in "AB"}
    first = {arm: mean(p for p, own in zip(pairs, order[::2]) if own == arm) for arm in "AB"}
    return dict(A=round(of["A"], 3), B=round(of["B"], 3), saved=[round(v, 3) for v in pairs], mean_saved=round(middle, 3),
                standard_error=round(error, 3), result=result, saved_with_A_first=round(first["A"], 3), saved_with_B_first=round(first["B"], 3))


def judged(file):
    """The three measures of one theorem's eight runs."""
    runs = read(file)
    return {key: judge([run[key] for run in runs]) for key in ("wall_s", "cpu_s", "maxrss_kib")}


def claim(rows, limits, crate):
    """What the runs of one theorem show, by the rules in limits.json."""
    wall, cpu, memory = rows["wall_s"], rows["cpu_s"], rows["maxrss_kib"]
    if "more in B" in {wall["result"], cpu["result"]}:
        return "loss: it takes longer with the patch"
    if memory["B"] > memory["A"]*(1+limits["memory_percent"]/100):
        return f"refused: it needs over {limits['memory_percent']}% more memory with the patch"
    if cpu["result"] != "less in B" or min(wall["saved_with_A_first"], wall["saved_with_B_first"]) <= 0:
        return "no gain shown"
    percent = 100*wall["mean_saved"]/wall["A"]
    if percent > limits["most_without_explanation_percent"]:
        return f"not claimed: {wall['mean_saved']} s are {percent:.1f}%, which is more than the estimate allows, so it needs an explanation first"
    said = f"gain: {cpu['mean_saved']} of {cpu['A']} processor seconds before the check. "
    if wall["result"] != "less in B":
        return said + f"In elapsed time that is not resolved ({wall['mean_saved']} s in the mean), so this is no shorter run."
    least, most = limits["expected_percent"][crate]
    size = "as expected" if least <= percent <= most else "less than expected" if percent < least else "more than expected"
    return said + f"It took {wall['mean_saved']} of {wall['A']} s less, {percent:.1f}%, {size}."


def decide(claims):
    if any(said.startswith(("loss", "refused", "not claimed")) for said in claims.values()):
        return "table.patch stays out for now, see the claims"
    if any(said.startswith("gain") for said in claims.values()):
        return "table.patch has shown its gain"
    return "no gain shown, so table.patch stays out"


def report(out, stages):
    """Whatever has run. A stage that failed or never started is named. A theorem's runs count only if its own stage passed."""
    limits = read(HERE / "limits.json")
    state = read(out / "stages.json") if (out / "stages.json").exists() else {}
    problems = [f"{tag}: {state.get(tag, 'not started')}" for tag in stages if state.get(tag) != "passed"]
    result = dict(limits=limits, problems=problems, times={}, claims={})
    for label in TARGETS:
        crate = label.split(":")[1]
        if state.get("time-"+crate) != "passed":
            continue
        try:
            result["times"][crate] = judged(out / ("time-"+crate) / "runs.json")
            result["claims"][crate] = claim(result["times"][crate], limits, crate)
        except (OSError, ValueError, KeyError) as error:
            problems.append(f"the runs of {crate} can't be read: {error}")
    result["claims"]["decision"] = "none, see problems" if problems else decide(result["claims"])
    return result
