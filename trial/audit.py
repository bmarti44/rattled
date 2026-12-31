# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Validate the run and compute the two ordered differences, keeping wall and CPU separate."""
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from statistics import mean
from urllib.parse import unquote, urlsplit

TARGETS = ("//compiler/backend/codegen/optimizing/passes/simplify:simplify", "//compiler/backend/codegen/baseline:x64_backend")
ORDER = ("A1", "B1", "B2", "A2")
NORMAL = tuple(t + "_test" for t in TARGETS)
SHARDED = "//tests/prover:refusals_test"
IDENTITY = ("//tests/prover:advice_test", "//tests/prover:authors_files_test")
CONTROLS = (SHARDED, "//tests/prover:refused_records_test",
            "//tests/prover/axioms:refusals_test", "//tests/prover:cutoff_test", "//tests/config:checked_test")
TESTS = {"identity": IDENTITY, "controls": CONTROLS, "normal": NORMAL}
CONTRACTS = ("contracts", "contracts.below", "contracts.layouts", "contracts.records")
STEPS = ("contracts", "theorem", "tests.theorem", "typing")
FILES = CONTRACTS + STEPS[1:]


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


def stem(label):
    return label[2:].replace(":", "/")


def output(base):
    root = Path("rattle/bazel-bin").resolve(strict=True)
    need(root.is_relative_to(base.resolve(strict=True) / "execroot") and root.name == "bin", "wrong Bazel tree")
    return root


def evict(base, retired, labels):
    """An edit, even a round trip through the negative case, is insufficient to prove a cache miss."""
    root = output(base)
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
    write(Path("times") / retired.name.removeprefix("retired-") / "evicted.json", sorted(moved))
    # Bazel can leave read-only directories. Free them before starting another large proof.
    for folder, _, _ in os.walk(retired):
        os.chmod(folder, 0o700)
    shutil.rmtree(retired)


def outputs(root):
    found = {}
    for label in TARGETS:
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


def sample(rows, hz, proc=Path("/proc")):
    """One observer reads the process totals for all threads. Do not count sandbox wrappers."""
    wanted = {stem(label) + ".theorem": label for label in TARGETS}
    for folder in proc.glob("[0-9]*"):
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
            status = (folder / "status").read_text(errors="replace")
            now = float((proc / "uptime").read_text().split()[0])
            stat = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
            key = folder.name + "." + stat[19]
            row = rows.setdefault(key, dict(label=label, output=dest, hwm_kib=0, swap_kib=0, count=0))
            row["age_s"] = now - int(stat[19])/hz
            row["user_ticks"], row["system_ticks"] = int(stat[11]), int(stat[12])
            row["count"] += 1
            for kind, field in (("VmHWM", "hwm_kib"), ("VmSwap", "swap_kib")):
                match = re.search(rf"(?m)^{kind}:\s+(\d+) kB$", status)
                if match:
                    row[field] = max(row[field], int(match[1]))
        except (OSError, ValueError, IndexError):
            continue  # The process may finish during the read.


def pressure():
    return {k: int(v) for k, v in (s.split() for s in Path("/proc/vmstat").read_text().splitlines())
            if k in ("pswpin", "pswpout", "oom_kill")}


def invoke(command, stream, folder):
    options = dict(cwd="rattle", stdout=stream, stderr=subprocess.STDOUT)
    if not folder:
        return subprocess.run(command, **options, check=False).returncode
    start = time.process_time()
    before = pressure()
    data = dict(hz=os.sysconf("SC_CLK_TCK"), processes={}, peak_used_kib=0)
    child = subprocess.Popen(command, **options)
    while True:
        try:
            status = child.wait(timeout=1)
            break
        except subprocess.TimeoutExpired:
            sample(data["processes"], data["hz"])
            ram = {s.split(":")[0]: int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines()}
            data["peak_used_kib"] = max(data["peak_used_kib"], ram["MemTotal"] - ram["MemAvailable"])
    data["pressure"] = {k: v - before[k] for k, v in pressure().items()}
    data["observer_cpu_s"] = time.process_time() - start
    write(folder / "sample.json", data)
    steps = {row["output"]: (row["user_ticks"]+row["system_ticks"])/data["hz"] for row in data["processes"].values()}
    with gzip.open(folder / "proofs-sampled.json.gz", "wt") as stream:
        json.dump({"steps": steps}, stream)
    return status


def untraced(log):
    need(not re.search(r"(?:^|\s)(?:(?:rattle|antt)-time|proof-(?:family|setup)|grind-work)-v\d+\b", log), "tracing active")


def events(folder):
    with gzip.open(folder / "profile.gz") as stream:
        return json.load(stream)["traceEvents"]


def fresh(trace, kind, label):
    title = f"Checking the {kind} of {label}"
    action = one((e for e in trace if e.get("name") == title and e.get("cat") == "action processing"
                  and e.get("args", {}).get("mnemonic") == "Rattle"+kind.title()), title)
    run = one((e for e in trace if e.get("name") == "subprocess.run" and e.get("ph") == "X"
               and e.get("cat") == "general information" and e["pid"] == action["pid"] and e["tid"] == action["tid"]
               and action["ts"] <= e["ts"] < e["ts"]+e["dur"] <= action["ts"]+action["dur"]), "subprocess " + title)
    return dict(start_us=run["ts"], command_s=run["dur"]/1e6, action_s=action["dur"]/1e6)


def warm(trace):
    for target in TARGETS:
        fresh(trace, "theorem", target+".tests")
        need(not any(e.get("name") == "Checking the theorem of "+target for e in trace), "measured proof ran during warmup")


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
    need(finished == set(labels) and seen == expected, ("missing test or shard", expected - seen))
    return sorted(seen)


def log_paths(folder):
    return {label: folder / (label.split(":")[1] + ".log") for label in IDENTITY}


def log_hashes(folder):
    return {label: file_hash(path) for label, path in log_paths(folder).items()}


def retain_logs(folder, results, bin_dir):
    """Capture both test actions' own complete logs while this output base is live."""
    for label, dest in log_paths(folder).items():
        result = one((e["testResult"] for e in results if "testResult" in e and e["id"]["testResult"]["label"] == label), label)
        item = one((f for f in result.get("testActionOutput", []) if f.get("name") == "test.log"), ("test.log", label))
        uri = urlsplit(item["uri"])
        need(uri.scheme == "file" and uri.netloc in ("", "localhost") and not uri.query and not uri.fragment, "not a local log")
        path = Path(unquote(uri.path))
        expected = bin_dir.parent / "testlogs" / stem(label) / "test.log"
        need(path.is_absolute() and expected.is_file() and path.resolve(strict=True) == expected.resolve(strict=True) == expected,
             ("wrong test log", label))
        data = expected.read_bytes()
        need(data and int(item.get("length", len(data))) == len(data), ("missing or truncated test log", label))
        dest.write_bytes(data)
    write(folder / "logs.json", log_hashes(folder))
    controls(results, IDENTITY)


def identity_evidence(out):
    folder = out / "identity"
    controls(read(folder / "tests.json"), IDENTITY)
    hashes = log_hashes(folder)
    need(hashes == read(folder / "logs.json"), "identity logs changed")
    build = read(out / "compiler.json")
    need((out / "inputs").read_text().splitlines()[1] == build["parent"], "wrong compiler parent")
    compiler = build["compiler_sha256"]
    need(re.fullmatch(r"[a-f0-9]{64}", compiler), "invalid compiler digest")
    receipt = (out / "compiler.sha256").read_text().splitlines()
    for name in ("rattle/build/stage3/rattle", "rattle/build/rattle"):
        entry = one((line for line in receipt if line.endswith("  "+name)), ("compiler digest", name))
        need(entry == compiler + "  " + name, "compiler digest mismatch")
    return dict(compiler_sha256=compiler, logs=hashes)


def usage(file, reject=False):
    wall, user, system, rss, code = file.read_text().splitlines()[-1].split(",")
    result = dict(wall_s=float(wall), cpu_s=round(float(user)+float(system), 2), maxrss_kib=int(rss))
    need(int(code) == int(reject) and all(math.isfinite(v) and v > 0 for v in result.values()), ("invalid GNU time", file))
    return result


def metrics(folder):
    data = read(folder / "sample.json")
    need(data["pressure"]["oom_kill"] == 0 and data["peak_used_kib"] > 0, "disturbed runner")
    trace = events(folder)
    names = [e["name"] for e in trace if e.get("cat") == "action processing"
             and e.get("args", {}).get("mnemonic") in ("RattleTheorem", "RattleTake")]
    wanted = ["Checking the theorem of "+t+s for t in TARGETS for s in ("", ".tests")]
    need(sorted(names) == sorted(wanted), "unexpected, restored or missing theorem")
    found = {}
    for target in TARGETS:
        runs = {step: fresh(trace, step, target) for step in ("contracts", "theorem", "typing")}
        runs["tests.theorem"] = fresh(trace, "theorem", target+".tests")
        row = one((r for r in data["processes"].values() if r["label"] == target), target)
        cpu = (row["user_ticks"]+row["system_ticks"])/data["hz"]
        command = runs["theorem"]["command_s"]
        gap = command - row["age_s"]
        need(row["count"] > 2 and row["hwm_kib"] > 0 and 0 < cpu <= 4*command+1 and -0.1 <= gap < max(5, 0.1*command),
             ("insufficient process coverage", target))
        found[target] = dict(cpu_lower_s=cpu, command_s=command, hwm_kib=row["hwm_kib"], swap_kib=row["swap_kib"],
                             unsampled_tail_bound_s=round(4*(max(0, gap)+0.05), 3), steps=runs)
    build = usage(folder / "build.time")
    need(len(data["processes"]) == 2 and sum(t["cpu_lower_s"] for t in found.values()) <= build["cpu_s"]+1, "CPU discrepancy")
    return dict(targets=found, build=build, observer_cpu_s=data["observer_cpu_s"], peak_used_kib=data["peak_used_kib"],
                pressure=data["pressure"])


def compare(runs):
    pairs = []
    for a, b in (("A1", "B1"), ("A2", "B2")):
        old, new = runs[a], runs[b]
        diff = {"build."+k: old["build"][k]-v for k, v in new["build"].items()}
        for t in TARGETS:
            x, y = old["targets"][t], new["targets"][t]
            for key in ("cpu_lower_s", "command_s", "hwm_kib"):
                diff[t+"."+key] = x[key]-y[key]
            diff[t+".cpu_s_conservative"] = x["cpu_lower_s"]-y["cpu_lower_s"]-y["unsampled_tail_bound_s"]
        for key in ("cpu_lower_s", "cpu_s_conservative"):
            diff["theorems."+key] = sum(diff[t+"."+key] for t in TARGETS)
        pairs.append({k: round(v, 3) for k, v in diff.items()})
    return dict(A1_minus_B1=pairs[0], A2_minus_B2=pairs[1], mean={k: round(mean(p[k] for p in pairs), 3) for k in pairs[0]})


def report(out, patch, marker, reject):
    data = read(out/"sources.json")
    results = {}
    files = {}
    for tag in ORDER:
        folder = out / tag
        need(read(folder/"sources.json") == data[tag[0]], "wrong source state")
        results[tag] = metrics(folder)
        files[tag] = read(folder/"outputs.json")
    for state in ("A", "B"):
        need(files[state+"1"] == files[state+"2"], ("nonreproducible proof outputs", state))
    expected = {stem(t)+"."+s for t in TARGETS for s in (*FILES, "theorem.cache")}
    need(all(set(row) == expected for row in files.values()), "missing output")
    changes = sorted(k for k in expected if files["A1"][k] != files["B1"][k])
    need(not any(".contracts" in k for k in changes), "contracts changed")
    for name, tests in TESTS.items():
        need(read(out/name/"sources.json") == data["B"], "wrong test state")
        controls(read(out/name/"tests.json"), tests)
    need(read(out/"normal"/"outputs.json") == files["B2"], "normal tests did not reproduce B2 outputs")
    warm(events(out/"warm"))
    fresh(events(out/"reject"), "theorem", TARGETS[0])
    need(read(out/"reject"/"sources.json") == data["N"] and read(out/"reject"/"refusal.json")["rejected_patch"] == reject,
         "missing negative control")
    costs = {k: usage(out/k/"build.time", k == "reject") for k in ("warm", *TESTS, "reject", *ORDER)}
    costs["compiler"] = usage(out/"compiler.time")
    total = {k: round(sum(row[k] for row in costs.values()), 2) for k in ("cpu_s", "wall_s")}
    return dict(patches=[patch, marker, reject], changed_outputs=changes, runs=results, saved=compare(results),
                identity=identity_evidence(out), commands=costs, command_totals=total)
