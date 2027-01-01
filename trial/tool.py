#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""tool.py COMMAND ARGUMENT...

command AQUERY STEP RESULT        the command of the one such step that Bazel lists.
argv COMMAND COMPILER OUTPUT [OPTION...]   it with another compiler and output, each word ended by a zero byte.
env COMMAND                       its variables, likewise.
watch FOLDER WORD...              runs the words, and notes twice a second what Linux says of the process and the machine.
self_test PROGRAM DUMP            whether the profiler's dump has what the self-test held.
symbols PROGRAM DUMP RESULT       the functions at each address that the dump has, the innermost of those inlined first.
show DUMP                         what held the memory at each full look, in MiB.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

PAGE = 4096
MIB = 1 << 20


def need(ok, why):
    if not ok:
        raise SystemExit(f"error: {why}")


def command(query, step, result):
    actions = [it for it in json.loads(Path(query).read_text(encoding="utf-8"))["actions"] if it["arguments"][1] == step]
    need(len(actions) == 1, f"{len(actions)} {step} steps")
    words = actions[0]["arguments"]
    need(words.count("--output") == 1 and words.count("--untracked") == 1, words[:6])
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
    at = words.index("--untracked")  # where proofs.bzl puts the option
    put(words[:at] + list(more) + words[at:])


def env(file):
    put(f"{key}={value}" for key, value in json.loads(Path(file).read_text(encoding="utf-8"))["env"].items())


def fields(file, *names):
    try:
        text = Path(file).read_text(encoding="utf-8")
    except (OSError, ProcessLookupError):
        return None
    found = dict(re.findall(r"(?m)^(\w+):\s+(\d+)", text))
    return [int(found.get(it, 0)) for it in names]


def watch(folder, *words):
    """A line for each look: microseconds, then KiB: the process's resident memory, its swap, its files; what the machine has available, and its free swap."""
    here = Path(folder)
    now = lambda: time.clock_gettime_ns(time.CLOCK_MONOTONIC) // 1000
    began = now()
    with (here / "said").open("w", encoding="utf-8") as said, (here / "each").open("w", encoding="utf-8") as each:
        child = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)

        def read():
            for line in child.stdout:
                said.write(f"{now()} {line.decode(errors='replace')}")

        reader = threading.Thread(target=read)
        reader.start()
        while True:
            pid, status, usage = os.wait4(child.pid, os.WNOHANG)
            if pid:
                break
            own = fields(f"/proc/{child.pid}/status", "VmRSS", "VmSwap", "RssFile")
            machine = fields("/proc/meminfo", "MemAvailable", "SwapFree")
            if own and machine:
                each.write(" ".join(map(str, [now(), *own, *machine])) + "\n")
            time.sleep(0.5)
        reader.join()
    child.returncode = code = os.waitstatus_to_exitcode(status)
    result = {"status": code, "clock_s": round((now() - began) / 1e6, 1), "user_s": usage.ru_utime, "system_s": usage.ru_stime, "peak_kib": usage.ru_maxrss, "began": began}
    (here / "usage.json").write_text(json.dumps(result), encoding="utf-8")
    print(json.dumps(result))
    sys.exit(0 if code == 0 else 1)


def read_dump(file):
    """Each full look as a dictionary, and the callers of each stack. A look that isn't whole is left out."""
    looks, stacks, steps, look = [], {}, [], None
    for line in Path(file).read_text(encoding="utf-8", errors="replace").splitlines():
        kind, *words = line.split(" ")
        if kind == "R":
            steps.append([int(it) for it in words])
        elif kind == "D":
            look = {"number": int(words[0]), "time": int(words[1]), "trace": int(words[2], 16), "name": " ".join(words[3:]), "memory": {}, "files": {}, "others": [], "sizes": {}, "classes": [], "threads": {}, "labels": {}, "held": {}}
        elif kind == "K":
            stacks[words[0]] = (int(words[1]), [int(it, 16) for it in words[2:]])
        elif look is None:
            continue
        elif kind == "M":
            look["memory"][words[0]] = [int(it) for it in words[1:]]
        elif kind == "F":
            look["files"][words[0]] = [int(it) for it in words[1:]]
        elif kind == "O":
            look["others"].append([int(words[0], 16), *(int(it) for it in words[1:])])
        elif kind == "W":
            look["order"] = [int(it) for it in words]
        elif kind == "H":
            look["sizes"][int(words[0])] = [int(it) for it in words[1:]]
        elif kind == "L":
            look["classes"].append([int(it) for it in words])
        elif kind == "P":
            look["pool"] = [int(it) for it in words]
        elif kind == "T":
            look["threads"][int(words[0])] = int(words[1])
        elif kind == "B":
            look["labels"][int(words[0])] = [int(it) for it in words[1:]]
        elif kind == "S":
            look["held"][words[0]] = [float(it) for it in words[1:]]
        elif kind == "E":
            look["ended"], look["status"] = int(words[1]), [int(it) for it in words[2:]]
            looks.append(look)
            look = None
    return looks, stacks, steps


def span_size(size):
    span = (4 if size > 1 << 15 else 16) * size
    return max(1 << span.bit_length() - (span & span - 1 == 0), 1 << 16)


def parts(look):
    """What each kind of memory takes, in MiB: here or swapped out."""
    pages = lambda it: sum(it[:2]) * PAGE / MIB
    memory = look["memory"]
    spans = sum(span_size(size) * count for size, _, _, count in look["classes"] if size) / MIB
    live = sum(it[2] for it in look["classes"] if it[0]) / MIB
    rounded = sum(it[0] * it[1] for it in look["classes"] if it[0]) / MIB
    free, _, released, extra, _ = look["pool"]
    own = sum(size * it[2] for size, it in look["sizes"].items()) / MIB
    resident, swapped, _ = look["status"]
    out = {
        "process": (resident + swapped) / 1024,
        "swapped": swapped / 1024,
        "antt_chunks": pages(memory["chunks"]),
        "antt_large": pages(memory["large"]),
        "antt_mapped": pages(memory["mapped"]),
        "stacks": pages(memory["stacks"]),
        "compiler_segments": pages(memory["segments"]),
        "others": pages(memory["others"]),
        "files": sum(pages(it) for it in look["files"].values()),
        "antt_asked_small": live,
        "antt_given_small": rounded,
        "antt_spans": spans,
        "antt_pooled": free / MIB,
        "antt_released": released * PAGE / MIB,
        "antt_large_asked": sum(it[2] for it in look["classes"] if not it[0]) / MIB,
        "profiler_extra": extra / MIB,
        "compiler_small_live": own,
        "noted_small": sum(it[0] for it in look["held"].values()) / MIB,
    }
    out["sum"] = sum(out[it] for it in ("antt_chunks", "antt_large", "antt_mapped", "stacks", "compiler_segments", "others", "files"))
    return out


def faults(look):
    """Why what this look says can't be used."""
    all_parts, at = parts(look), f"look {look['number']} ({look['name']})"
    runs, wrong = look.get("order", (0, -1))
    if wrong:
        yield f"at {at}, {wrong} of {runs} runs of pages are out of order"
    if abs(all_parts["sum"] - all_parts["process"]) > 4 + all_parts["process"] * 0.02:
        yield f"at {at} the parts have {all_parts['sum']:.0f} MiB, and the process {all_parts['process']:.0f}"
    # a block is noted for each MiB on the average, so this is four times the usual error
    if abs(all_parts["noted_small"] - all_parts["antt_asked_small"]) > 4 * max(all_parts["antt_asked_small"], 1) ** 0.5:
        yield f"at {at} {all_parts['noted_small']:.0f} MiB are noted of {all_parts['antt_asked_small']:.0f} in small blocks"


def show(file):
    looks, _, steps = read_dump(file)
    began = steps[0][0]
    names = list(parts(looks[0]))
    print("seconds " + " ".join(names) + " name")
    for look in looks:
        print(f"{(look['time'] - began) / 1e6:.1f} " + " ".join(f"{it:.0f}" for it in parts(look).values()) + " " + look["name"])
    print(f"{len(looks)} looks, each of which took {sum(it['ended'] - it['time'] for it in looks) / 1e6 / len(looks):.2f} s on the average")
    # A look that is off gives no share. If it is the one at the peak, or if many are, none of them does.
    off = {look["number"]: list(faults(look)) for look in looks}
    for it in off.values():
        for why in it:
            print(f"WRONG: {why}")
    most = max(looks, key=lambda it: sum(it["status"][:2]))
    need(not any("out of order" in why for it in off.values() for why in it), "Linux's list of pages was misread")
    need(not off[most["number"]], "the look at the peak is off, so this profile gives no share")
    need(sum(map(bool, off.values())) * 10 <= len(looks), "too many looks are off, so this profile gives no share")


def slide(program, looks):
    """How far from its place in the file the program was loaded."""
    listed = subprocess.run(["nm", program], check=True, capture_output=True, text=True).stdout
    found = {int(it.split()[0], 16) for it in listed.splitlines() if re.search(r" [tT] .*8profiled5trace", it)}
    need(len(found) == 1, f"{len(found)} functions are called `trace`")
    at = {look["trace"] for look in looks}
    need(len(at) == 1, "the program moved")
    return at.pop() - found.pop()


def named(program, looks, stacks):
    """By address as the dump has it. A caller's address is where it goes on, so the call is before that."""
    moved = slide(program, looks)
    addresses = sorted({it for _, callers in stacks.values() for it in callers if it})
    groups = [addresses[i :: os.cpu_count()] for i in range(os.cpu_count())]
    asked = []
    for group in groups:
        child = subprocess.Popen(["addr2line", "-a", "-i", "-f", "-C", "-e", program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        text = "".join(f"{max(it - moved - 1, 0):#x}\n" for it in group)
        box = []
        thread = threading.Thread(target=lambda child=child, text=text, box=box: box.append(child.communicate(text)[0]))
        thread.start()
        asked.append((group, thread, box))
    out = {}
    for group, thread, box in asked:
        thread.join()
        rows = []
        for line in box[0].splitlines():
            if re.fullmatch(r"0x[0-9a-f]+", line):
                rows.append([])
            else:
                rows[-1].append(line)
        need(len(rows) == len(group), f"{len(rows)} answers for {len(group)} addresses")
        for at, lines in zip(group, rows):
            out[at] = [[lines[i], lines[i + 1].rsplit("/src/", 1)[-1]] for i in range(0, len(lines) - 1, 2)]
    return out


def symbols(program, file, result):
    looks, stacks, _ = read_dump(file)
    found = named(program, looks, stacks)
    with Path(result).open("w", encoding="utf-8") as out:
        for at, names in found.items():
            out.write(json.dumps([f"{at:x}", names]) + "\n")
    unknown = sum(1 for it in found.values() if not it or it[-1][0] == "??")
    print(f"{len(found)} addresses, {unknown} of them without a name, in {len(stacks)} stacks")


def self_test(program, file):
    looks, stacks, _ = read_dump(file)
    by_name = {it["name"]: it for it in looks}
    need({"begun", "all is held", "small ones are free", "all is free"} <= set(by_name), f"only these looks: {sorted(by_name)}")
    names = named(program, looks, stacks)
    held = by_name["all is held"]
    wanted = {"holds_small": 200 + 200 / 48 * 8, "holds_medium": 300, "holds_large": 256, "holds_grown": 125, "frees_all": 0, "leaves_holes": 50, "deep": 30, "maps_much": 100}
    found = dict.fromkeys(wanted, 0.0)
    for stack, (weight, _, pages, large, _) in held["held"].items():
        callers = " ".join(it[0] for at in stacks[stack][1] for it in names.get(at, ()))
        for name in found:
            if re.search(rf"(::|\d){name}\b", callers):
                found[name] += pages * PAGE / MIB if name == "maps_much" else (weight + large) / MIB
    wrong = []
    for name, size in wanted.items():
        # a block is noted for each MiB on the average, so this is four times the usual error
        room = 4 * max(size, 1) ** 0.5
        print(f"{name}: {found[name]:.0f} MiB noted, {size:.0f} held")
        if abs(found[name] - size) > room:
            wrong.append(f"{name} has {found[name]:.0f} MiB instead of {size:.0f}")
    for look in looks:
        all_parts = parts(look)
        print(f"{look['name']}: " + ", ".join(f"{key} {value:.0f}" for key, value in all_parts.items()))
        wrong.extend(faults(look))
        chunks = all_parts["antt_spans"] + all_parts["antt_pooled"] + all_parts["antt_released"]
        # (A span needn't have been touched whole: a block can be larger than what is written to it, and the last ones of a span unused.)
        if not all_parts["antt_asked_small"] * 0.9 - 2 <= all_parts["antt_chunks"] <= chunks + 2:
            wrong.append(f"at `{look['name']}` the spans have {chunks:.0f} MiB, and their pages {all_parts['antt_chunks']:.0f}")
    now = parts(held)
    exact = now["antt_asked_small"] + now["antt_large_asked"]
    should = sum(wanted.values()) - wanted["maps_much"]
    if abs(exact - should) > 0.02 * should:
        wrong.append(f"the counters have {exact:.0f} MiB instead of {should:.0f}")
    if now["antt_spans"] - now["antt_given_small"] < 180:
        wrong.append("the holes don't show")
    if parts(by_name["all is free"])["antt_asked_small"] > 2:
        wrong.append("blocks that are free are still counted")
    for it in wrong:
        print(f"WRONG: {it}")
    need(not wrong, f"{len(wrong)} things are wrong")
    print("the self-test passed")


if __name__ == "__main__":
    done = {it.__name__: it for it in (command, argv, env, watch, self_test, symbols, show)}
    need(sys.argv[1:2] and sys.argv[1] in done, __doc__)
    done[sys.argv[1]](*sys.argv[2:])
