# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read what each run left behind, and compare the two compilers. Wall time and processor time stay separate."""
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
PROC = Path("/proc")
TARGETS = ("//compiler/proving/proof-terms:proof_terms", "//compiler/resolve:resolve",
           "//compiler/backend/codegen/optimizing/passes/simplify:simplify")
# Small proved crates. The first six have `async` code, whose functions have opaque types in their goals. The last two have
# functions that call each other in a cycle, with a size to state.
SMALL = ("//tests/prover/tactics:tactics", "//tests/prover/limited_blocks:limited_blocks",
         "//tests/prover/clause_names:clause_names", "//tests/programs/destructors/layers/mid:mid",
         "//tests/programs/impl_trait/pipes:pipes", "//tests/programs/later/delays:delays",
         "//tests/prover/derives/trees:trees", "//tests/prover/derives/rings:rings")
ORDER = ("A1", "B1", "B2", "A2")
CONTRACTS = ("contracts", "contracts.below", "contracts.layouts", "contracts.records")
STEPS = ("contracts", "theorem", "tests.theorem", "typing")
FILES = CONTRACTS + STEPS[1:]
# What stages.patch says. `round` and `collect` come once for each round of functions.
MARKS = ["plan", "functions", "early", "project", "goals", "generate", "round", "collect", "cite", "check"]
PHASES = "load resolve check mir typed assemble files read merge inputs prove finish".split()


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


def remove(tree):
    """Bazel leaves folders that can't be written to."""
    for folder, _, _ in os.walk(tree):
        os.chmod(folder, 0o700)
    shutil.rmtree(tree)


def evict(root, retired, labels, receipt):
    """Moves away all that an earlier run left for these labels, so that Bazel has to make it again."""
    retired.mkdir(mode=0o700)
    moved = []
    for label in labels:
        for suffix in FILES + tuple(step + ".cache" for step in STEPS):
            path = root / (stem(label) + "." + suffix)
            need(not path.is_symlink() and path.parent.resolve() == path.parent, "linked output")
            if path.exists():
                need(path.is_dir() if suffix.endswith(".cache") else path.is_file(), "wrong kind of output")
                if path.is_dir():
                    path.chmod(0o700)
                path.rename(retired / path.name)
                moved.append(str(path.relative_to(root)))
            need(not path.exists(), "stale proof output")
    write(receipt, sorted(moved))
    remove(retired)  # to have the room before another large proof


def outputs(root, labels):
    found = {}
    for label in labels:
        for suffix in FILES:
            name = stem(label) + "." + suffix
            file = root / name
            need(file.resolve(strict=True) == file and file.is_file(), ("invalid proof file", name))
            size = file.stat().st_size
            if suffix in STEPS:
                need((size == 0) == (suffix == "tests.theorem"), ("empty proof or unexpected tests", name))
            found[name] = {"bytes": size, "sha256": file_hash(file)}
        cache = stem(label) + ".theorem.cache"
        checked = hashlib.sha256()
        files = sorted((root / cache).rglob("*.oantt"))
        need(files, ("no checked modules", label))
        for file in files:
            need(file.resolve(strict=True) == file and file.is_file(), "linked module")
            checked.update(str(file.relative_to(root)).encode() + b"\0" + bytes.fromhex(file_hash(file)))
        found[cache] = {"modules": len(files), "sha256": checked.hexdigest()}
    return found


def every_file(root, groups=("compiler", "library", "bazel", "tests"), some=False):
    """All that a compiler wrote in these folders of Bazel's output: interfaces, contracts, theorems and checked modules."""
    found = {}
    ends = tuple("." + suffix for suffix in FILES) + (".oantt", ".rti", ".rtc", ".hashes", ".linked-theorem")
    for group in groups:
        for path in (root / group).rglob("*"):
            name = path.relative_to(root)
            if path.is_file() and (path.name.endswith(ends) or any(p.endswith((".cache", "_logic")) for p in name.parts)):
                need(not path.is_symlink(), ("linked proof file", str(name)))
                found[str(name)] = file_hash(path)
    need(found or some, "no proof files")
    return found


def planted(root, label, scratch):
    """Whether both comparisons name what differs, on a copy of one crate's files: one byte, one file less and one more."""
    package = label[2:].split(":")[0]
    copy = scratch / "bin"
    shutil.copytree(root / package, copy / package)
    for folder, _, _ in os.walk(copy):
        os.chmod(folder, 0o700)
    whole, own = every_file(copy, [package]), outputs(copy, [label])
    need(whole == every_file(root, [package]) and own == outputs(root, [label]), "a copy differs")
    theorem, cache = stem(label) + ".theorem", stem(label) + ".theorem.cache"
    module = str(min((copy / cache).rglob("*.oantt")).relative_to(copy))
    found = {}
    for kind, name, known in (("byte", theorem, [theorem]), ("byte", stem(label)+".contracts", [stem(label)+".contracts"]),
                              ("byte", module, [cache]), ("less", module, [cache]), ("more", cache+"/Planted.oantt", [cache])):
        path = copy / name
        good = path.read_bytes() if path.exists() else None
        if kind == "byte":
            path.chmod(0o600)
            path.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
        elif kind == "less":
            path.unlink()
        else:
            path.write_bytes(b"planted")
        named = [different(whole, every_file(copy, [package])), different(own, outputs(copy, [label]))]
        found[f"{kind} {name}"] = named
        need(named == [[name], known], ("a planted difference isn't named alone", kind, name, named))
        if good is None:
            path.unlink()
        else:
            path.write_bytes(good)
    need(whole == every_file(copy, [package]), "the copy wasn't restored")
    shutil.rmtree(copy)
    return found


def first_difference(a, b):
    """Where two versions of an output part, to look into it later."""
    if not (a.is_file() and b.is_file()):
        return "missing or a folder"
    offset = 0
    with a.open("rb") as left, b.open("rb") as right:
        while True:
            x, y = left.read(2**20), right.read(2**20)
            if x != y:
                at = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                return dict(offset=offset+at, A=x[at:at+48].hex(), B=y[at:at+48].hex(), sizes=[a.stat().st_size, b.stat().st_size])
            if not x:
                return None
            offset += len(x)


def sample(rows, hz, labels):
    """One observer reads the process totals for all threads. Do not count sandbox wrappers."""
    wanted = {stem(label) + ".theorem": label for label in labels}
    for folder in PROC.glob("[0-9]*"):
        try:
            if folder.stat().st_uid != os.getuid() or (folder / "comm").read_bytes().strip() != b"rattle":
                continue
            args = (folder / "cmdline").read_bytes().decode(errors="replace").split("\0")
            if Path(args[0]).name != "rattle" or args[1] != "theorem":
                continue
            dest = args[args.index("--output")+1]
            label = wanted.get(dest.partition("/bin/")[2])
            if not label or args[args.index("--crate-name")+1] != label.split(":")[1]:
                continue
            try:
                program = os.stat(folder / "exe")
                program = [program.st_dev, program.st_ino]
            except OSError:
                program = None  # It has just ended, or this system doesn't tell.
            status = (folder / "status").read_text(errors="replace")
            now = float((PROC / "uptime").read_text().split()[0])
            stat = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
            key = folder.name + "." + stat[19]
            row = rows.setdefault(key, dict(label=label, hwm_kib=0, swap_kib=0, peak_kib=0, series=[], programs=[]))
            if program and program not in row["programs"]:
                row["programs"].append(program)
            row["series"].append([round(now - int(stat[19])/hz, 2), int(stat[11]) + int(stat[12])])
            sizes = {kind: int(size) for kind, size in re.findall(r"(?m)^(VmHWM|VmRSS|VmSwap):\s+(\d+) kB$", status)}
            if len(sizes) == 3:
                row["hwm_kib"], row["swap_kib"] = max(row["hwm_kib"], sizes["VmHWM"]), max(row["swap_kib"], sizes["VmSwap"])
                # What lies in swap is in no resident size, so a run that had to swap would look smaller.
                row["peak_kib"] = max(row["peak_kib"], sizes["VmHWM"], sizes["VmRSS"] + sizes["VmSwap"])
        except (OSError, ValueError, IndexError):
            continue  # The process may finish during the read.


def pressure():
    return {k: int(v) for k, v in (s.split() for s in (PROC / "vmstat").read_text().splitlines())
            if k in ("pswpin", "pswpout", "oom_kill")}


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


def invoke(command, tree, stream, deadline, labels, file):
    """Runs one Bazel command. With labels, it samples the processes of their theorems once a second."""
    start = time.process_time()
    before = pressure()
    data = dict(hz=os.sysconf("SC_CLK_TCK"), processes={}, peak_used_kib=0)
    child = subprocess.Popen(command, cwd=tree / "rattle", stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    while True:
        try:
            status = child.wait(timeout=1)
            break
        except subprocess.TimeoutExpired:
            if time.monotonic() > deadline:
                stop(child)
                raise Late("stopped at the time limit") from None
            if labels:
                sample(data["processes"], data["hz"], labels)
                ram = {s.split(":")[0]: int(s.split()[1]) for s in (PROC / "meminfo").read_text().splitlines()}
                data["peak_used_kib"] = max(data["peak_used_kib"], ram["MemTotal"] - ram["MemAvailable"])
    if labels:
        data["pressure"] = {k: v - before[k] for k, v in pressure().items()}
        data["observer_cpu_s"] = time.process_time() - start
        write(file, data)
    return status


def events(folder):
    with gzip.open(folder / "profile.gz") as stream:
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


def warm(trace):
    for target in TARGETS:
        fresh(trace, "theorem", target+".tests")
        need(not any(e.get("name") == "Checking the theorem of "+target for e in trace), "measured proof ran during warmup")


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
    phases = {name: int(value)/1e6 for name, value in phases}
    workers, check, declarations, reused, elab, admission = map(int, one(
        re.findall(r"(?m)^antt-time-v1 \d+ check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", data), "AnTT check of " + label))
    need(workers == 4 and declarations > 0 and reused == 0 and 0 < check/1e6 <= phases["prove"],
         ("unexpected workers, reuse or times", label))
    return dict(phases=phases, declarations=declarations, check_s=check/1e6, kernels_s=(elab+admission)/1e6)


def marks(log, label):
    """What stages.patch said in the theorem's own process: when each stage began, and what the process had used by then."""
    title = "Checking the theorem of " + label + ":\n"
    data = one((s for s in re.split(r"(?m)^INFO: From ", log) if s.startswith(title)), title.strip())
    found = []
    for name, now, held, own in re.findall(r"(?m)^rattled-stage-v1 (\w+) (\d+) (\d+) (.+)$", data):
        words = own.rsplit(") ", 1)[1].split()
        found.append(dict(stage=name, at_s=int(now)/1e6, held_mib=round(int(held)/2**20, 1), ticks=int(words[11])+int(words[12])))
    order = [row["stage"] for row in found]
    rounds = (len(order) - len(MARKS) + 2)//2
    need(rounds > 0 and order == MARKS[:6] + ["round", "collect"]*rounds + MARKS[8:], ("unexpected stages", label, order))
    need(all(a["at_s"] <= b["at_s"] and a["ticks"] <= b["ticks"] for a, b in zip(found, found[1:])), ("a clock went back", label))
    return found


def stretches(found, hz):
    """How long each stage took by the clock and in processor time, all rounds together, and the memory at each mark."""
    wall, cpu = {}, {}
    for a, b in zip(found, found[1:]):
        wall[a["stage"]] = wall.get(a["stage"], 0) + b["at_s"] - a["at_s"]
        cpu[a["stage"]] = cpu.get(a["stage"], 0) + (b["ticks"]-a["ticks"])/hz
    start, rounds = found[0]["at_s"], [row for row in found if row["stage"] in ("round", "collect", "cite")]
    return dict(wall_s={k: round(v, 3) for k, v in wall.items()}, cpu_s={k: round(v, 2) for k, v in cpu.items()},
                held_mib={row["stage"]: row["held_mib"] for row in found if row["stage"] not in ("round", "collect")},
                # For each round: when it begins, and what is held then, when its answers have come, and when it's all collected.
                rounds=[dict(begins_s=round(a["at_s"]-start, 1), attempts_s=round(b["at_s"]-a["at_s"], 2), collects_s=round(c["at_s"]-b["at_s"], 2),
                             held_mib=[a["held_mib"], b["held_mib"], c["held_mib"]])
                        for a, b, c in zip(rounds[::2], rounds[1::2], rounds[2::2])])


def ticks_at(series, age):
    """Processor ticks at that age, on a straight line between the samples before and after it."""
    before = [row for row in series if row[0] <= age]
    after = [row for row in series if row[0] > age]
    need(before and after, "the start of the check wasn't sampled")
    (x, p), (y, q) = before[-1], after[0]
    return p + (q-p)*(age-x)/(y-x)


def metrics(folder, labels):
    data = read(folder / "sample.json")
    need(data["pressure"]["oom_kill"] == 0 and data["peak_used_kib"] > 0, "disturbed runner")
    trace = events(folder)
    names = [e["name"] for e in trace if e.get("cat") == "action processing"
             and e.get("args", {}).get("mnemonic") in ("RattleTheorem", "RattleTake")]
    wanted = ["Checking the theorem of "+t+s for t in labels for s in ("", ".tests")]
    need(sorted(names) == sorted(wanted), "unexpected, restored or missing theorem")
    compiler = read(folder / "compiler.json")
    log = (folder / "bazel.log").read_text(errors="replace")
    found = {}
    for target in labels:
        steps = {step: fresh(trace, step, target) for step in ("contracts", "theorem", "typing")}
        row = one((r for r in data["processes"].values() if r["label"] == target), target)
        need(row["programs"] in ([compiler["file"]], []), ("a theorem ran another compiler", target))
        told = markers(log, target)
        command, last = steps["theorem"], row["series"][-1]
        cpu, gap = last[1]/data["hz"], command - last[0]
        need(len(row["series"]) > 2 and row["hwm_kib"] > 0 and 0 < cpu <= 4*command+1 and -0.1 <= gap < max(5, 0.1*command),
             ("insufficient process coverage", target))
        # The check is nearly the last thing that the command does.
        start = sum(told["phases"].values()) - told["phases"]["finish"] - told["check_s"]
        stages = stretches(marks(log, target), data["hz"])
        wall, rounds_s = stages["wall_s"], stages["wall_s"]["round"] + stages["wall_s"]["collect"]
        found[target] = dict(goals_s=wall["goals"], goals_cpu_s=stages["cpu_s"]["goals"], rounds_s=round(rounds_s, 3),
                             goals_to_rounds=round(wall["goals"]/rounds_s, 5), stages=stages,
                             command_s=command, generation_s=told["phases"]["prove"]-told["check_s"], check_s=told["check_s"],
                             generation_cpu_s=round(ticks_at(row["series"], start)/data["hz"], 2), cpu_lower_s=cpu,
                             kernels_s=told["kernels_s"], peak_mib=round(row["peak_kib"]/1024, 1), hwm_mib=round(row["hwm_kib"]/1024, 1),
                             swap_mib=round(row["swap_kib"]/1024, 1),
                             declarations=told["declarations"], phases=told["phases"], steps=steps,
                             program_seen=row["programs"] == [compiler["file"]])
    return dict(targets=found, build=usage(folder / "build.time"), observer_cpu_s=data["observer_cpu_s"],
                peak_used_mib=round(data["peak_used_kib"]/1024, 1), pressure=data["pressure"], compiler=compiler["sha256"])


def judge(values):
    """A size counts only if both pairs agree and both exceed what the same compiler differs by from run to run."""
    found = {f"{x}_minus_{y}": round(values[x]-values[y], 3)
             for x, y in (("A1", "B1"), ("A2", "B2"), ("A1", "A2"), ("B1", "B2")) if x in values and y in values}
    if len(found) < 4:
        return dict(found, result="incomplete")
    *pairs, one_a, one_b = found.values()
    if pairs[0]*pairs[1] <= 0 or min(map(abs, pairs)) <= max(abs(one_a), abs(one_b)):
        result = "not resolved"
    else:
        result = "less in B" if pairs[0] > 0 else "more in B"
    return dict(found, mean_saved=round(mean(pairs), 3), result=result)


def claim(rows, crate, limits):
    """What this crate's theorem shows, by the rules in limits.json. `rows` has the crate's own differences."""
    goals, whole = rows["goals_s"], rows["command_s"]
    saved, share = goals["mean_saved"], rows["goals_share"]
    for key, what in (("goals_s", "stating the goals"), ("generation_s", "generation and setup"), ("command_s", "the whole command")):
        if rows[key]["result"] == "more in B":
            return f"loss: {what} takes longer with the change"
    if {goals["result"], rows["goals_to_rounds"]["result"]} != {"less in B"}:
        return "no gain shown"
    if rows["memory_grew"]:
        return f"refused: with swap, the peak memory is over {limits['memory_percent']}% higher in both pairs"
    if rows["price_too_high"]:
        return "refused: stating the goals takes more additional processor time than it saves by the clock, in both pairs"
    if share > limits["most_without_explanation_share"]:
        return f"not claimed: {share:.1%} is more than four processors can save, so it needs an explanation first"
    least, most = limits["expected_goals_share"][crate]
    size = "as expected" if least <= share <= most else "less than expected" if share < least else "more than expected"
    said = [f"gain, {size}: {share:.1%} of the time to state the goals, {saved} s by the clock."]
    for key, what in (("goals_cpu_s", "Processor time of that stage"), ("generation_s", "Generation and setup"),
                      ("command_s", "The whole command"), ("check_s", "The AnTT check, with the same input")):
        row = rows[key]
        said.append(f"{what}: {row['A1_minus_B1']} and {row['A2_minus_B2']} s less ({row['result']}).")
    if whole["result"] != "less in B":
        said.append("So this is no shorter run.")
    return " ".join(said)


def compare(runs, limits):
    """Differences between the runs there are, and claims if there are all four."""
    rows, tags = {}, [tag for tag in ORDER if tag in runs]
    for target in TARGETS:
        need(len({runs[tag]["targets"][target]["declarations"] for tag in tags}) <= 1, ("different declarations", target))
        need(len({len(runs[tag]["targets"][target]["stages"]["rounds"]) for tag in tags}) <= 1, ("different rounds", target))
        rows[target.split(":")[1]] = {key: judge({tag: runs[tag]["targets"][target][key] for tag in tags}) for key in (
            "goals_s", "goals_cpu_s", "goals_to_rounds", "rounds_s", "generation_s", "generation_cpu_s", "check_s", "kernels_s",
            "cpu_lower_s", "command_s", "peak_mib")}
    build = {key: judge({tag: runs[tag]["build"][key] for tag in tags}) for key in ("wall_s", "cpu_s")}
    claims = {}
    if len(tags) == len(ORDER):
        for target in TARGETS:
            crate = target.split(":")[1]
            peaks = {tag: runs[tag]["targets"][target]["peak_mib"] for tag in tags}
            rows[crate]["memory_grew"] = all(peaks[b] > peaks[a]*(1+limits["memory_percent"]/100) for a, b in (("A1", "B1"), ("A2", "B2")))
            goals, cpu = rows[crate]["goals_s"], rows[crate]["goals_cpu_s"]
            rows[crate]["price_too_high"] = all(-cpu[pair] > max(goals[pair], 0) for pair in ("A1_minus_B1", "A2_minus_B2"))
            rows[crate]["goals_share"] = round(goals["mean_saved"] / mean(runs[tag]["targets"][target]["goals_s"] for tag in ("A1", "A2")), 4)
            claims[crate] = claim(rows[crate], crate, limits)
        claims["the small crates"] = "nothing about time: each compiler proves them once"
    return dict(differences=dict(rows, build=build), claims=claims)


def report(out, stages):
    """Whatever has run. A stage that failed or never started is named, and then nothing is claimed."""
    limits = read(HERE / "limits.json")
    state = read(out / "stages.json") if (out / "stages.json").exists() else {}
    problems = [f"{tag}: {state.get(tag, 'not started')}" for tag in stages if state.get(tag) != "passed"]
    runs, files = {}, {}
    for tag in ORDER:
        try:
            files[tag] = read(out / tag / "outputs.json")
            runs[tag] = metrics(out / tag, TARGETS)
        except (OSError, ValueError, KeyError) as error:
            if state.get(tag) == "passed":
                problems.append(f"{tag} can't be read: {error}")
    for left, right in (("A1", "A2"), ("B1", "B2"), ("A1", "B1")):
        if left in files and right in files and different(files[left], files[right]):
            problems.append(f"{left} and {right} wrote different files: {different(files[left], files[right])}")
    counts = {}
    for name in ("small", "every"):
        a, b = (out / (name+arm+".json.gz") for arm in "AB")
        if not (a.exists() and b.exists()):
            problems.append(f"no comparison of {name}")
            continue
        a, b = (json.loads(gzip.decompress(path.read_bytes())) for path in (a, b))
        counts[name] = len(a)
        if different(a, b):
            problems.append(f"{name}: {len(different(a, b))} different files, such as {different(a, b)[:8]}")
    controls = {}
    for name, file in (("planted", "noticed.json"), ("direct", "found.json")):
        file = out / name / file
        controls[name] = read(file) if file.exists() else "no result"
    # For these only the hash of Bazel's copy says which compiler ran, since the sampler couldn't look at the process.
    unseen = [f"{tag} {target}" for tag, run in runs.items() for target, row in run["targets"].items() if not row["program_seen"]]
    result = dict(runs=runs, equal_files=counts, controls=controls, problems=problems, limits=limits, compiler_not_seen_running=unseen)
    try:
        result.update(compare(runs, limits))
    except ValueError as error:
        problems.append(str(error))
    if problems:
        result["claims"] = {"all": "nothing is claimed, see problems"}
    return result
