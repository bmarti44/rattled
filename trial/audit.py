# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What the trial's runs have to show, and what may be claimed from them."""
import gzip
import hashlib
import json
import math
import os
import re
import signal
import subprocess
import time
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
PROC = Path("/proc")
TERMS = "//compiler/proving/proof-terms:proof_terms"
SIMPLE = "//compiler/backend/codegen/optimizing/passes/simplify:simplify"
TYPES, CORE = "//compiler/types:types", "//library/core:core"
TARGETS = (TERMS, SIMPLE)  # whose generation is measured
KNOWN = (TERMS, "//compiler/resolve:resolve", SIMPLE, TYPES)  # trial 441 proved these too, and the next six
# Small proved crates with `async` code, which has goals and definitions of its own kinds.
FUTURES = ("//tests/prover/tactics:tactics", "//tests/prover/limited_blocks:limited_blocks",
           "//tests/prover/clause_names:clause_names", "//tests/programs/destructors/layers/mid:mid",
           "//tests/programs/impl_trait/pipes:pipes", "//tests/programs/later/delays:delays")
SHARDED = "//tests/prover:refusals_test"
CONTROLS = (SHARDED, "//tests/prover:refused_records_test",
            "//tests/prover/axioms:refusals_test", "//tests/prover:cutoff_test", "//tests/config:checked_test")
ORDER = "ABBAABBA"
STEPS = ("contracts", "theorem", "tests.theorem", "typing")
FILES = ("contracts", "contracts.below", "contracts.layouts", "contracts.records", *STEPS[1:])
PHASES = "load resolve check mir typed assemble files read merge inputs prove finish".split()
CUT = "the trial stops before the check of antt"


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


def output(tree, base):
    root = (tree / "rattle/bazel-bin").resolve(strict=True)
    need(root.is_relative_to(base.resolve(strict=True) / "execroot") and root.name == "bin", "wrong Bazel tree")
    return root


def is_folder(name):
    return name.endswith((".cache", "_logic"))


def every_file(root):
    """All that a compiler wrote in Bazel's output: interfaces, contracts, theorems and checked modules."""
    found = {}
    ends = tuple("." + suffix for suffix in FILES) + (".oantt", ".rti", ".rtc", ".hashes", ".linked-theorem")
    for group in ("compiler", "library", "bazel", "tests"):
        for path in (root / group).rglob("*"):
            name = path.relative_to(root)
            if path.is_file() and (path.name.endswith(ends) or any(map(is_folder, name.parts))):
                need(not path.is_symlink(), ("linked proof file", str(name)))
                found[str(name)] = file_hash(path)
    need(found, "no proof files")
    return found


def grouped(files):
    """One hash for each file, but only one for all files of a folder of checked modules."""
    groups = {}
    for name, value in files.items():
        parts = name.split("/")
        end = next((i for i, part in enumerate(parts) if is_folder(part)), len(parts)-1)
        groups.setdefault("/".join(parts[:end+1]), {})[name] = value
    return {group: next(iter(found.values())) if list(found) == [group] else f"{len(found)} files, {digest(found)}"
            for group, found in groups.items()}


def against(found, known):
    """Which of 441's files or folders differ or are missing. Only core's own steps should add any."""
    new = sorted(found.keys() - known.keys())
    return dict(compared=len(known), different=[name for name in sorted(known) if found.get(name) != known[name]], new=new,
                unknown=[name for name in new if not re.fullmatch(r"library/core/core\.(tests\.theorem|theorem|typing)(\.cache)?", name)])


def step_of(name):
    """The output of the step that wrote a file or folder, such as X.contracts for X.contracts.below."""
    found = re.fullmatch(r"(.*?\.(?:contracts|tests\.theorem|theorem|typing))(\..*)?", name)
    return found and found[1]


def step_files(folder, name, called):
    """All that a step wrote beside its output, wherever that is, with the names that Bazel gives them."""
    found = {}
    for path in folder.iterdir():
        if path.name == name or path.name.startswith(name + "."):
            for file in path.rglob("*") if path.is_dir() else [path]:
                if file.is_file():
                    found[called + str(file.relative_to(folder))[len(name):]] = file_hash(file)
    need(called in found, ("the step wrote no output", called))
    return found


def sample(rows):
    """One observer keeps how each step was called, and its peak memory. Do not count sandbox wrappers."""
    for folder in PROC.glob("[0-9]*"):
        try:
            if folder.stat().st_uid != os.getuid() or (folder / "comm").read_bytes().strip() != b"rattle":
                continue
            args = (folder / "cmdline").read_bytes().decode().split("\0")[:-1]
            if Path(args[0]).name != "rattle" or args[1] not in ("contracts", "theorem", "typing"):
                continue
            made = args[args.index("--output")+1].partition("/bin/")[2]
            started = (folder / "stat").read_text().rsplit(") ", 1)[1].split()[19]
            row = rows.setdefault(made, dict(args=args, env={}, peak_kib=0, processes=[]))
            if folder.name + "." + started not in row["processes"]:
                row["processes"].append(folder.name + "." + started)
            if not row["env"]:
                # Bazel gives a step few variables. Only the two that change how it runs are of interest.
                words = (folder / "environ").read_bytes().decode().split("\0")
                row["env"] = dict(word.split("=", 1) for word in words if word.startswith(("GLIBC_TUNABLES=", "RATTLED_PROOF_TIMES=")))
            sizes = {kind: int(size) for kind, size in re.findall(r"(?m)^(VmHWM|VmRSS|VmSwap):\s+(\d+) kB$", (folder / "status").read_text())}
            if len(sizes) == 3:
                # What lies in swap is in no resident size, so a run that had to swap would look smaller.
                row["peak_kib"] = max(row["peak_kib"], sizes["VmHWM"], sizes["VmRSS"] + sizes["VmSwap"])
        except (OSError, ValueError, IndexError):
            continue  # The process may finish during the read.


def command_of(rows, made, program, target):
    """The same step by another compiler and with another output. Nothing else of the command changes."""
    need(made in rows and len(rows[made]["processes"]) == 1, ("not seen just once", made))
    args, env = list(rows[made]["args"]), rows[made]["env"]
    need(set(env) == {"GLIBC_TUNABLES", "RATTLED_PROOF_TIMES"} and env["RATTLED_PROOF_TIMES"] == "1", ("unknown environment", made))
    at = args.index("--output")+1
    need(args.count("--output") == 1 and sum(args[at] in word for word in args) == 1, "the output isn't named just once")
    args[0], args[at] = str(program), str(target)
    return args, dict(env, PATH="/usr/bin:/bin", LC_ALL="C")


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


def invoke(command, tree, stream, deadline, file=None):
    """Runs one Bazel command. With a file, it looks four times a second at the steps that it starts."""
    rows = {}
    child = subprocess.Popen(command, cwd=tree / "rattle", stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    while True:
        try:
            status = child.wait(timeout=0.25)
            break
        except subprocess.TimeoutExpired:
            if time.monotonic() > deadline:
                stop(child)
                raise Late("stopped at the time limit") from None
            if file:
                sample(rows)
    if file:
        write(file, rows)
    return status


def events(folder):
    with gzip.open(folder / "profile.gz", "rt") as stream:
        return json.load(stream)["traceEvents"]


def fresh(trace, kind, label):
    """The action has to have run a program of its own. Anything taken from an earlier run has none."""
    title = f"Checking the {kind} of {label}"
    action = one((e for e in trace if e.get("name") == title and e.get("cat") == "action processing"
                  and e.get("args", {}).get("mnemonic") == "Rattle"+kind.title()), title)
    run = one((e for e in trace if e.get("name") == "subprocess.run" and e.get("ph") == "X"
               and e.get("cat") == "general information" and e["pid"] == action["pid"] and e["tid"] == action["tid"]
               and action["ts"] <= e["ts"] < e["ts"]+e["dur"] <= action["ts"]+action["dur"]), "subprocess " + title)
    return run["dur"]/1e6


def controls(stream, labels):
    finished, seen = set(), set()
    for event in stream:
        for kind in ("testSummary", "testResult"):
            if kind not in event:
                continue
            key, row = event["id"][kind], event[kind]
            test = key["label"]
            summary = kind == "testSummary"
            need(row.get("overallStatus" if summary else "status") == "PASSED" and not row.get("cachedLocally")
                 and not row.get("executionInfo", {}).get("cachedRemotely") and int(row.get("totalNumCached", 0)) == 0,
                 ("missing, failed or cached test", test))
            if summary:
                need(test not in finished, "repeated test")
                finished.add(test)
            else:
                need(key.get("run", 1) == key.get("attempt", 1) == 1, "rerun")
                entry = (test, int(key.get("shard", 1)))
                need(entry not in seen, "repeated result")
                seen.add(entry)
    expected = {(name, i) for name in labels for i in range(1, 4 if name == SHARDED else 2)}
    need(finished == set(labels) and seen == expected, ("missing test or shard", sorted(expected - seen)))
    return sorted(seen)


def usage(file, code=0):
    wall, user, system, rss, status = file.read_text().splitlines()[-1].split(",")
    result = dict(wall_s=float(wall), cpu_s=round(float(user)+float(system), 2), maxrss_kib=int(rss))
    need(int(status) == code and all(math.isfinite(v) and v > 0 for v in result.values()), ("invalid GNU time", file.name))
    return result


def markers(log, label):
    """What the theorem's own process said about its phases and about the AnTT check."""
    title = "Checking the theorem of " + label + ":\n"
    data = one((s for s in re.split(r"(?m)^INFO: From ", log) if s.startswith(title)), title.strip())
    crate = label.split(":")[1]
    phases = re.findall(rf"(?m)^rattle-time-v1 {crate} theorem\.(\w+) (\d+)$", data)
    need([name for name, _ in phases] == PHASES, ("unexpected theorem phases", label))
    prove = int(dict(phases)["prove"])/1e6
    check, reused = map(int, one(re.findall(r"(?m)^antt-time-v1 \d+ check \d+ (\d+) \d+ (\d+) \d+ \d+$", data), "AnTT check of " + label))
    need(reused == 0 and 0 < check/1e6 <= prove, ("reuse or unexpected times", label))
    return dict(check_s=check/1e6, generation_s=round(prove-check/1e6, 3))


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


def claim(rows, limits, crate):
    """What the short runs of one theorem show, by the rules in limits.json."""
    wall, cpu, memory = rows["wall_s"], rows["cpu_s"], rows["maxrss_kib"]
    if "more in B" in {wall["result"], cpu["result"]}:
        return "loss: it takes longer with the patch"
    if memory["B"] > memory["A"]*(1+limits["memory_percent"]/100):
        return f"refused: it needs over {limits['memory_percent']}% more memory with the patch"
    if cpu["result"] != "less in B" or min(wall["saved_with_A_first"], wall["saved_with_B_first"]) <= 0:
        return "no gain shown"
    if wall["mean_saved"] > limits["most_without_explanation_s"]:
        return f"not claimed: {wall['mean_saved']} s is more than the estimate allows, so it needs an explanation first"
    said = f"gain: {cpu['mean_saved']} of {cpu['A']} processor seconds before the check. "
    if wall["result"] != "less in B":
        return said + f"In elapsed time that is not resolved ({wall['mean_saved']} s in the mean), so this is no shorter run."
    least, most = limits["expected_s"][crate]
    size = "as expected" if least <= wall["mean_saved"] <= most else "less than expected" if wall["mean_saved"] < least else "more than expected"
    return said + f"It took {wall['mean_saved']} of {wall['A']} s less, {size}."


def decide(claims, whole, limits):
    grew = [crate for crate, row in whole.items() if row["peak_mib"] > max(row["peak_mib_in_441"])*(1+limits["memory_percent"]/100)]
    if grew:
        return f"table.patch stays out for now: the whole step of {', '.join(grew)} needed over {limits['memory_percent']}% more memory than in 441"
    if any(said.startswith(("loss", "refused", "not claimed")) for said in claims.values()):
        return "table.patch stays out for now, see the claims"
    if any(said.startswith("gain") for said in claims.values()):
        return "table.patch has shown its gain"
    return "no gain shown, so table.patch stays out"


def report(out, stages):
    """Whatever has run. A stage that failed or never started is named, and then nothing is claimed."""
    limits, known = read(HERE / "limits.json"), read(HERE / "known.json")
    state = read(out / "stages.json") if (out / "stages.json").exists() else {}
    problems = [f"{tag}: {state.get(tag, 'not started')}" for tag in stages if state.get(tag) != "passed"]
    result = dict(limits=limits, problems=problems, equal={}, times={}, whole={}, claims={})
    for tag in ("all", "coreK", "typesW"):
        file = out / tag / "compared.json"
        if file.exists():
            result["equal"][tag] = found = read(file)
            if found["different"]:
                problems.append(f"{tag}: {len(found['different'])} differ, such as {found['different'][:6]}. {found.get('blame', '')}")
            if found.get("unknown"):
                problems.append(f"{tag}: 441 didn't have {found['unknown'][:6]}, so nothing says whether they are right")
        elif state.get(tag) == "passed":
            problems.append(f"no comparison of {tag}")
    try:
        log, rows = (out / "all/bazel.log").read_text(errors="replace"), read(out / "all/steps.json")
        for label in KNOWN:
            crate = label.split(":")[1]
            result["whole"][crate] = dict(markers(log, label), peak_mib=round(rows[stem(label)+".theorem"]["peak_kib"]/1024, 1),
                                          peak_mib_in_441=known["peak_mib"][crate])
    except (OSError, ValueError, KeyError) as error:
        problems.append(f"the whole steps can't be read: {error}")
    for label in TARGETS:
        crate = label.split(":")[1]
        try:
            runs = read(out / ("time-"+crate) / "runs.json")
            result["times"][crate] = {key: judge([run[key] for run in runs]) for key in ("wall_s", "cpu_s", "maxrss_kib")}
            result["claims"][crate] = claim(result["times"][crate], limits, crate)
        except (OSError, ValueError, KeyError) as error:
            problems.append(f"the runs of {crate} can't be read: {error}")
    result["claims"] = {"all": "nothing is claimed, see problems"} if problems else {
        **result["claims"], "decision": decide(result["claims"], result["whole"], limits)}
    return result
