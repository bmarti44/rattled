# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read what each run left behind, and compare the three compilers. Wall time and processor time stay separate."""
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
TARGETS = {"simplify": "//compiler/backend/codegen/optimizing/passes/simplify:simplify"}
# R1 is for its steps, which are the same in each run.
RUNS = {"simplify": ("A1", "C1", "C2", "A2", "R1")}
# What a checked module says of each item that it holds, by the numbers in antt-bytes/src/reads.rs.
KINDS = {0: "scope", 1: "statement", 2: "body", 5: "shared", 8: "place", 10: "spelling", 12: "axioms"}
CONTRACTS = ("contracts", "contracts.below", "contracts.layouts", "contracts.records")
STEPS = ("contracts", "theorem", "tests.theorem", "typing")
FILES = CONTRACTS + STEPS[1:]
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


def numbers(data, at):
    """An unsigned number in seven-bit groups, the lowest first, and where it ends."""
    value = shift = 0
    while True:
        byte = data[at]
        at, value, shift = at+1, value | (byte & 127) << shift, shift+7
        if byte < 128:
            return value, at


def shown(data):
    """The list of what a module shows, as {(kind, name): hash}. AnTT writes it in antt-bytes/src/reads.rs, `encode_reads`."""
    need(data[:4] == b"ARD2", "not a list of what a module shows")
    count, at = numbers(data, 4)
    names, found = [], {}
    for _ in range(count):
        size, at = numbers(data, at)
        names.append(data[at:at+size].decode())
        at += size
    count, at = numbers(data, at)
    for _ in range(count):
        kind = KINDS[data[at]]
        name, at = numbers(data, at+1)
        digest = data[at:at+32]
        owner, at = numbers(data, at+32)
        need(len(digest) == 32 and owner == 0 and (kind, names[name]) not in found, "a damaged list")
        found[kind, names[name]] = digest.hex()
    need(at == len(data), "more behind the list")
    return found


def module(data):
    """A checked module (.oantt): the lines of its head, a hash of its kernel items as written, and what it shows of each."""
    need(data.startswith(b"--@ antt-checked "), "not a checked module")
    head, found, rest = data.partition(b"\n--@ body ")
    size, _, body = rest.partition(b"\n")
    need(found and int(size) == len(body), "a damaged module")
    lines = {}
    for line in head.split(b"\n"):
        need(line.startswith(b"--@ "), "a damaged head")
        key, _, value = line[4:].partition(b" ")
        lines.setdefault(key.decode(), []).append(value.decode())
    reads = lines["reads"][0].split()
    need(reads[0] == "complete", "a module that doesn't say all that it read")
    end = len(body) - int(reads[2])
    start = end - int(lines["shows"][0])
    need(0 < start <= end, "damaged lengths")
    return dict(head=lines, items=hashlib.sha256(body[:start]).hexdigest(), shown=shown(body[start:end]))


def plain(name):
    """A declaration's name without the number of its piece. A large generated module is divided into numbered pieces."""
    return re.sub(r"-?'?\.piece'[0-9_]+", "", name)


def declared(owner, kind, name):
    """The declaration that an entry of the module `owner` is about, or "" for a whole table of names.

    An opaque declaration `D` is three items: `@{D}` with its proof, `D` and `D.@unfolding`. An entry of a spelling has the
    view before it, and no module."""
    if kind == "spelling":
        name = name.split(" ", 1)[1]
        return "" if name in ("", ".") else owner + "." + name
    return re.sub(r"@\{(.*)\}", r"\1", name).removesuffix(".@unfolding")


def compare_modules(a, b, owner):
    """What two versions of one module say differently. The places of its items count only as an order."""
    old, new = a["shown"], b["shown"]
    items = [{name for kind, name in side if kind == "statement"} for side in (old, new)]
    names = [{declared(owner, "statement", name) for name in side} for side in items]
    gone, added = names[0]-names[1], names[1]-names[0]
    changed, tables = {}, False
    for key in old.keys() | new.keys():
        name = declared(owner, *key)
        if key[0] != "place" and old.get(key) != new.get(key) and name not in gone | added:
            if name:
                changed.setdefault(name, set()).add(key[0])
            else:
                tables = True
    places = [sorted(items[0] & items[1], key=lambda name: side.get(("place", name), "")) for side in (old, new)]
    return dict(gone=sorted(gone), added=sorted(added), changed={name: sorted(kinds) for name, kinds in sorted(changed.items())},
                head=different(a["head"], b["head"]), same_tables=not tables, same_items=a["items"] == b["items"], same_order=places[0] == places[1])


def compare_caches(a, b):
    """Two folders of checked modules. Of those that aren't equal byte for byte, what they say differently."""
    files = [{str(file.relative_to(side)): file for file in side.rglob("*") if file.is_file()} for side in (a, b)]
    both = files[0].keys() & files[1].keys()
    modules = sorted(name for name in both if name.endswith(".oantt"))
    need(modules, "no checked modules")
    changed = [name for name in sorted(both) if file_hash(files[0][name]) != file_hash(files[1][name])]
    found = {name: compare_modules(*(module(side[name].read_bytes()) for side in files), name.removesuffix(".oantt"))
             for name in changed if name in modules}
    return dict(modules=len(modules), only_in_one=sorted(files[0].keys() ^ files[1].keys()), different=found,
                other_files=[name for name in changed if name not in modules])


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
    for target in TARGETS.values():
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


def families(log, label):
    """AnTT's rows per family: declarations, worker seconds of the elaborator and of the kernels, and steps of both."""
    title = "Checking the theorem of " + label + ":\n"
    data = one((s for s in re.split(r"(?m)^INFO: From ", log) if s.startswith(title)), title.strip())
    found = {}
    for line in re.findall(r"(?m)^proof-family-v1 \d+ (.*)$", data):
        name, *row = line.split()
        if name not in ("begin", "end"):
            row = list(map(int, row))
            found[name] = dict(n=row[0], elab_s=row[2]/1e6, kernel_s=row[3]/1e6, steps=row[6], kernel_steps=row[7])
    need(found, "no rows per family")
    return found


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
        found[target] = dict(command_s=command, generation_s=told["phases"]["prove"]-told["check_s"], check_s=told["check_s"],
                             generation_cpu_s=round(ticks_at(row["series"], start)/data["hz"], 2), cpu_lower_s=cpu,
                             kernels_s=told["kernels_s"], peak_mib=round(row["peak_kib"]/1024, 1), hwm_mib=round(row["hwm_kib"]/1024, 1),
                             swap_mib=round(row["swap_kib"]/1024, 1),
                             declarations=told["declarations"], phases=told["phases"], steps=steps,
                             program_seen=row["programs"] == [compiler["file"]], families=families(log, target))
    return dict(targets=found, build=usage(folder / "build.time"), observer_cpu_s=data["observer_cpu_s"],
                peak_used_mib=round(data["peak_used_kib"]/1024, 1), pressure=data["pressure"], compiler=compiler["sha256"])
