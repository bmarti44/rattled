#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""tool.py COMMAND ARGUMENT...

name ORDINARY MADE RESULT      an image with the build ID of the ordinary one, so that both compilers take the same inputs. Only for this run.
made_of RECORD WORKSPACE CHANGED   Cargo's record of what an image is made from has the older ones of these changed files, and nothing from elsewhere.
command AQUERY STEP RESULT     the command of the one such step that Bazel lists.
argv COMMAND COMPILER OUTPUT [OPTION...]   it with another compiler and output, each word ended by a zero byte.
env COMMAND                    its variables, likewise.
busy                           the time by the clock, and the seconds that all processors have worked since the machine started.
judge FOLDER CRATE LSCPU RESULT    what each run took, whether all made the same, and what the rule below says.

THE RULE, written before any run. AnTT's own timers cover the elaborating and the kernels. The files are written outside them.
So `outside`, the step's processor seconds less those of the timers, is what the option can lower. Two equal runs of `simplify`
differed by 2 of 447 s there (run 52989174856), and by 26 of 1,214 s in all their processor seconds.

A crate SAVES if all of this holds, for C against A (or against B, if A is missing):
1. Every run ended well and made the same theorem, byte for byte, as Bazel's own step, and the same other results. A and B left the
   same module files. C left only the mark that says it has none.
2. `outside` of both C is below that of both A, and the means are at least 15 s apart.
3. The mean of all processor seconds is lower in C, too. So nothing that got dearer inside the timers is hidden.
4. The largest peak of memory of C is at most 5% above that of A.
The trial succeeds if `simplify` saves and the other two keep 1, 3 and 4. A time by the clock is claimed only if both C are
below both A there, too. Otherwise it is calculated from the processor seconds, and called so.

At most this can go, by the profile of run 52981936955: 6.8% of the processor seconds of `simplify`, 7.3% of `proof_terms` and
7.7% of `resolve`. More than that would need an explanation before anyone believes it.
"""
import json
import re
import struct
import sys
import time
from pathlib import Path

MOST = {"simplify": 6.8, "proof_terms": 7.3, "resolve": 7.7}
APART, PEAK = 15, 1.05


def need(ok, why):
    if not ok:
        raise SystemExit(f"error: {why}")


def build_id(data):
    """Where the 20 bytes of the build ID are in a little-endian ELF file of 64 bits."""
    need(data[:6] == b"\x7fELF\x02\x01", "not such an ELF file")
    (table,) = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    found = set()
    for i in range(count):
        kind, _, offset, _, _, length = struct.unpack_from("<IIQQQQ", data, table + i * size)
        at, end = offset, offset + length
        while kind == 4 and at + 12 <= end:
            name, desc, note = struct.unpack_from("<III", data, at)
            start = at + 12 + (name + 3) // 4 * 4
            if note == 3 and data[at + 12 : at + 12 + name] == b"GNU\0":
                need(desc == 20, "another kind of build ID")
                found.add(start)
            at = start + (desc + 3) // 4 * 4
    need(len(found) == 1, f"{len(found)} build IDs")
    return found.pop()


def name(ordinary, made, result):
    old, new = Path(ordinary).read_bytes(), bytearray(Path(made).read_bytes())
    a, b = build_id(old), build_id(new)
    need(old[a : a + 20] != new[b : b + 20], "the other sources changed nothing")
    new[b : b + 20] = old[a : a + 20]
    Path(result).write_bytes(new)
    Path(result).chmod(0o755)


def made_of(record, workspace, changed):
    here, (_, _, names) = Path(workspace).resolve(), Path(record).read_text(encoding="utf-8").partition(": ")
    files = {Path(it.replace("\\ ", " ")).resolve() for it in re.split(r"(?<!\\)\s+", names) if it}
    outside = sorted(str(it) for it in files if not it.is_relative_to(here))
    need(not outside, f"the image is made from what isn't in the workspace: {outside}")
    changed = [*Path(changed).read_text(encoding="utf-8").split(), *(f"{it}/src/lib.rs" for it in ("antt/crates/antt-elab", "rattle/compiler/antt-facade"))]
    need(len(changed) > 5, f"only these files changed: {changed}")
    for it in changed:
        need((here / "older" / it).resolve() in files, f"the older {it} isn't in the image")
        new = here / it.replace("rattle/compiler/antt-facade/", "facade/")
        need(new.is_file() and new.resolve() not in files, f"this commit's {it} is in the older image")
    print(f"made of {len(files)} files, with the older ones of {', '.join(sorted(changed))}")


def fault(file, old, new):
    text = Path(file).read_text(encoding="utf-8")
    need(text.count(old) == 1, f"{file} has {old!r} {text.count(old)} times")
    Path(file).write_text(text.replace(old, new), encoding="utf-8")


def command(query, step, result):
    actions = [it for it in json.loads(Path(query).read_text(encoding="utf-8"))["actions"] if it["arguments"][1] == step]
    need(len(actions) == 1, f"{len(actions)} {step} steps")
    words = actions[0]["arguments"]
    need(words.count("--output") == 1 and words.count("--untracked") == (step != "typing"), words[:6])
    need(not any(word.startswith("@") or word.endswith(".params") for word in words), "a word that stands for a file")
    need("--trial" not in words and "--no-module-files" not in words, "not the step of an ordinary build")
    env = {it["key"]: it.get("value", "") for it in actions[0].get("environmentVariables", [])}
    Path(result).write_text(json.dumps({"words": words, "env": env}, indent=1), encoding="utf-8")


def put(words):
    sys.stdout.write("".join(word + "\0" for word in words))


def argv(file, compiler, output, *more):
    words = json.loads(Path(file).read_text(encoding="utf-8"))["words"]
    words[0] = compiler
    words[words.index("--output") + 1] = output
    at = words.index("--untracked") if more else len(words)  # where proofs.bzl puts the option
    put(words[:at] + list(more) + words[at:])


def env(file):
    put(f"{key}={value}" for key, value in json.loads(Path(file).read_text(encoding="utf-8"))["env"].items())


def busy():
    first = Path("/proc/stat").read_text(encoding="utf-8").split("\n", 1)[0].split()
    user, nice, system, _, _, irq, soft = map(int, first[1:8])
    print(time.clock_gettime(time.CLOCK_MONOTONIC), (user + nice + system + irq + soft) / 100)


def measured(folder, label):
    """What one run took, as far as it says so."""
    here = Path(folder)
    clock, user, system, memory, status = (here / f"{label}.usage").read_text(encoding="utf-8").splitlines()[-1].split(",")
    before, after, written = ([float(it) for it in line.split()] for line in (here / f"{label}.busy").read_text(encoding="utf-8").splitlines())
    checks, families, phases = [], {}, {}
    for line in (here / f"{label}.log").read_text(encoding="utf-8").splitlines():
        words = line.split()
        if words[0] == "antt-time-v1" and words[2] == "check":
            checks.append([int(it) for it in words[3:]])
        elif words[0] == "proof-family-v1" and words[2] not in ("begin", "end"):
            families[words[2]] = round((int(words[5]) + int(words[6])) / 1e6, 1)
        elif words[0] == "rattle-time-v1":
            phases[words[2]] = round(int(words[3]) / 1e6, 1)
    count, kilobytes, digest = (here / f"{label}.cache").read_text(encoding="utf-8").strip().split(",")
    cpu = float(user) + float(system)
    timers = [sum(row[i] for row in checks) / 1e6 for i in (4, 5)]
    return {
        "status": int(status),
        "clock_s": float(clock),
        "cpu_s": round(cpu, 1),
        "system_s": float(system),
        "checks": len(checks),
        "elaborator_s": round(timers[0], 1),
        "kernels_s": round(timers[1], 1),
        "outside_s": round(cpu - sum(timers), 1),
        "machine_busy_s": round(after[1] - before[1], 1),
        "until_written_s": [round(written[0] - after[0], 1), round(written[1] - after[1], 1)],
        "peak_mib": int(memory) // 1024,
        "cache_files": int(count),
        "cache_mib": int(kilobytes) // 1024,
        "cache_digest": digest,
        "phases_s": phases,
        "families_s": families,
    }


def pair(runs, one, other):
    """The means of both runs of two arms, and whether the second's are both lower."""
    out = {}
    for key in ("clock_s", "cpu_s", "outside_s", "elaborator_s", "kernels_s", "machine_busy_s", "peak_mib"):
        a, b = ([runs[f"{arm}{k}"][key] for k in (1, 2)] for arm in (one, other))
        out[key] = {"means": [round(sum(a) / 2, 1), round(sum(b) / 2, 1)], "less": round((sum(a) - sum(b)) / 2, 1), "less_percent": round(100 * (1 - sum(b) / sum(a)), 2), "both_lower": max(b) < min(a), "equal_runs_apart": [round(abs(a[0] - a[1]), 1), round(abs(b[0] - b[1]), 1)]}
    return out


def judge(folder, crate, lscpu, result):
    here = Path(folder)
    labels = sorted(it.stem for it in here.glob("*.usage"))
    need(labels in (["A1", "A2", "B1", "B2", "C1", "C2"], ["B1", "B2", "C1", "C2"]), f"only these runs: {labels}")
    runs = {it: measured(folder, it) for it in labels}
    read = lambda label, what: (here / f"{label}.{what}").read_text(encoding="utf-8")
    old = labels[0][0]
    wrong = [f"{it} ended with {row['status']}" for it, row in runs.items() if row["status"] != 0]
    wrong += [f"{it} has {row['checks']} rows of AnTT's times" for it, row in runs.items() if row["checks"] != 1]
    results = {it: read(it, "results") for it in labels}
    theorem = re.findall(r"(?m)^([0-9a-f]{64})  \./out\.theorem$", results[labels[0]])
    if theorem != [(here / "by-bazel").read_text(encoding="utf-8").strip()]:
        wrong.append("the theorem isn't that of Bazel's own step")
    wrong += [f"{it} made other results than {labels[0]}" for it in labels if results[it] != results[labels[0]]]
    with_files = [it for it in labels if it[0] != "C"]
    wrong += [f"{it} left other module files than {labels[0]}" for it in with_files if (runs[it]["cache_digest"], runs[it]["cache_files"]) != (runs[labels[0]]["cache_digest"], runs[labels[0]]["cache_files"])]
    wrong += [f"{it} left files: {read(it, 'left').split()[:5]}" for it in ("C1", "C2") if read(it, "left").split() != ["./out.theorem.cache/no-module-files"]]
    if runs[labels[0]]["cache_files"] < 2:
        wrong.append("the arms with files left hardly any")
    told = pair(runs, old, "C")
    a, c = (max(runs[f"{arm}{k}"]["peak_mib"] for k in (1, 2)) for arm in (old, "C"))
    rule = {
        "1 the same files": not wrong,
        "2 outside the timers: both lower, and 15 s apart": told["outside_s"]["both_lower"] and told["outside_s"]["less"] >= APART,
        "3 fewer processor seconds in all": told["cpu_s"]["less"] > 0,
        "4 memory": c <= a * PEAK,
    }
    saves = all(rule.values())
    clock = told["clock_s"]
    by_clock = clock["less"] if clock["both_lower"] else round(told["cpu_s"]["less"] / (told["cpu_s"]["means"][0] / clock["means"][0]), 1)
    (processor,) = re.findall(r"(?m)^Model name: *(.+)$", Path(lscpu).read_text(encoding="utf-8"))
    out = {
        "crate": crate,
        "processor": processor,
        "older_compiler": old == "A",
        "wrong": wrong,
        "rule": rule,
        "saves": saves,
        "seconds_by_the_clock": [by_clock, "measured" if clock["both_lower"] else "calculated"],
        "more_than_the_profile_allows": told["cpu_s"]["less_percent"] > MOST[crate] + 1,
        "said_the_same": all(read(it, "said") == read(labels[0], "said") for it in labels),
        f"C than {old}": told,
        **({"B than A": pair(runs, "A", "B"), "C than B": pair(runs, "B", "C")} if old == "A" else {}),
        "runs": runs,
    }
    Path(result).write_text(json.dumps(out, indent=1), encoding="utf-8")
    for it in sorted(labels, key=lambda it: it[1] + it[0] if it[1] == "1" else "2" + chr(200 - ord(it[0]))):
        row = runs[it]
        print(f"{it}: clock {row['clock_s']:6.1f}, processor {row['cpu_s']:7.1f}, elaborator {row['elaborator_s']:6.1f}, kernels {row['kernels_s']:6.1f}, outside {row['outside_s']:6.1f} s, peak {row['peak_mib']} MiB, {row['cache_files']} files with {row['cache_mib']} MiB")
    print(json.dumps({key: value for key, value in out.items() if key != "runs"}, indent=1))
    need(not wrong, "; ".join(wrong))


if __name__ == "__main__":
    done = {it.__name__: it for it in (name, made_of, command, argv, env, busy, judge)}
    need(sys.argv[1:2] and sys.argv[1] in done, __doc__)
    done[sys.argv[1]](*sys.argv[2:])
