#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""audit.py TIMES: what the steps say that they hand to AnTT, compared between the trial's compilers, and judged by limits.json.

It reads what trial/run.py kept, also of a run that stopped early. Whatever is missing counts as unequal.
"""

import gzip
import hashlib
import json
import os
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIMITS = json.loads((HERE / "limits.json").read_text())
WEIGHTS = json.loads((HERE / "weights.json").read_text())
CRATES = WEIGHTS["crates"]
STEPS = ("contracts", "theorem", "typing")
PARTS = ("prover", "roots", "layout", "logic", "libraries", "limits", "below", "own cache", "tables", "carry", "options")
STOPPED = 87  # how a step ends that was told to stop where AnTT would begin

CORE, STD, RESOLVE = "library/core:core", "library/std:std", "compiler/resolve:resolve"
SIMPLIFY = "compiler/backend/codegen/optimizing/passes/simplify:simplify"
FOUR = (CORE, STD, RESOLVE, SIMPLIFY)
HEADER, ORDER = "compiler/cli/header:file_header", "compiler/backend/codegen/optimizing/passes/order:block_order"
LAYOUT = "compiler/backend/codegen/optimizing/x86/layout:x64_layout"  # it reads the contracts of ORDER

# What each control has to change: the steps whose sum has to be another one, each with the part where that should show.
CONTROLS = {
    "limit": {(HEADER, "theorem"): "limits", (LAYOUT, "theorem"): "limits"},
    "clause": {
        (ORDER, "contracts"): "libraries",
        (ORDER, "theorem"): "below",
        (LAYOUT, "contracts"): "below",
        (LAYOUT, "theorem"): "below",
    },
    "option": {(HEADER, "contracts"): "layout", (HEADER, "theorem"): "layout"},
    "proof": {(HEADER, "theorem"): "libraries"},
    "logic": {(HEADER, "contracts"): "logic", (HEADER, "theorem"): "logic"},
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


# What a log says


def steps(text):
    """Each action's lines in Bazel's log, which prints one action after another. Bash writes the last line of each."""
    found, lines = [], []
    for line in text.splitlines():
        kind, _, rest = line.partition(" ")
        if kind == "handed-exit-v1":
            step, output, status = rest.split(" ")
            found.append(one_step(step, output, int(status), lines))
            lines = []
        elif re.fullmatch(r"handed(-\w+)?-v1", kind):
            lines.append((kind, rest))
    need(not lines, "lines of a step without its end")
    return found


def one_step(step, output, status, lines):
    package, _, file = output.rpartition("/")
    it = {"step": step, "crate": f"{package}:{file.rpartition('.')[0]}", "output": output, "status": status}
    it["handed"] = [json.loads(rest) for kind, rest in lines if kind == "handed-v1"]
    it["ends"] = [json.loads(rest) for kind, rest in lines if kind == "handed-end-v1"]
    it["cannot"] = [rest for kind, rest in lines if kind == "handed-cannot-v1"]
    times = [rest.split(" ") for kind, rest in lines if kind == "handed-time-v1"]
    need(len(times) == 1 and times[0][:2] == [step, output], f"{output} hasn't its own time")
    need(it["handed"] or not it["ends"], f"{output} has an answer to nothing")
    it["seconds"] = [float(word) for word in times[0][2:]]
    for record in it["handed"] + it["ends"]:
        need(record["words"][0] == step and record["words"][2].endswith("/bin/" + output), f"{output} has lines of another step")
        need(record["pid"] == it["handed"][0]["pid"], f"{output} has lines of two processes")
    return it


def by_step(all_steps):
    return {(it["crate"], it["step"]): it for it in all_steps if it["step"] in STEPS}


# Whether two compilers hand over the same


def sum_of(parts):
    """The observer's sum of its parts: each name and each part's sum, with its length before it."""
    texts = [text.encode() for pair in parts.items() for text in pair]
    return hashlib.sha256(b"".join(len(text).to_bytes(8, "little") + text for text in texts)).hexdigest()


def differs(one, other):
    """None if AnTT gets the same, else in which parts not. A step that stopped has only its first handing over."""
    a, b = one["handed"], other["handed"]
    if not a and not b and one["status"] == other["status"] == 0:
        return None  # a step with nothing to check
    if not a or not b:
        return ["nothing was handed over"]
    if STOPPED not in (one["status"], other["status"]) and len(a) != len(b):
        return ["another number of times"]
    parts = sorted({name for x, y in zip(a, b) for name in x["parts"] if x["parts"][name] != y["parts"].get(name)})
    return parts or None


def beside(one, other):
    """The same for what only the work after AnTT reads."""
    return sorted(
        {name for x, y in zip(one["handed"], other["handed"]) for name in x["after"] if x["after"][name] != y["after"].get(name)}
    )


def rows(one, other):
    """The names of the libraries, folders and interfaces whose sums differ."""
    found = {}
    for kind in ("libraries", "folders", "caches", "interfaces"):
        a, b = ({json.dumps(row) for record in it["handed"][:1] for row in record[kind]} for it in (one, other))
        names = sorted({json.loads(row)[0] for row in a ^ b})
        if names:
            found[kind] = {"differ": len(names), "of": len(a), "first": names[:12]}
    return found


def result(it):
    """What came out, but for when and where."""
    return [{name: value for name, value in end.items() if name not in ("pid", "words", "times")} for end in it["ends"]]


def compare(one, other):
    """Two compilers' steps, by crate and step."""
    found = {}
    for key in sorted(one.keys() & other.keys()):
        a, b = one[key], other[key]
        parts = differs(a, b)
        row = found[" ".join(key)] = {"equal": parts is None}
        if parts:
            row.update(parts=parts, rows=rows(a, b))
        if a["handed"] and b["handed"] and beside(a, b):
            row["after"] = beside(a, b)
        if a["status"] == b["status"] == 0:
            row["same_result"] = result(a) == result(b)
    return found


def share(pair, step, among=None):
    """How much of a step's time in the full run belongs to crates with equal input. The time is the whole crate's."""
    chosen = {crate: it[step] for crate, it in CRATES.items() if step in it and (among is None or crate in among)}
    equal = {crate for crate in chosen if pair.get(f"{crate} {step}", {}).get("equal")}
    seen = {crate for crate in chosen if f"{crate} {step}" in pair}
    total = sum(chosen.values())
    return {
        "crates": len(chosen),
        "measured": len(seen),
        "equal": len(equal),
        "seconds": round(total),
        "equal_share": round(sum(chosen[crate] for crate in equal) / total, 4) if total else None,
        "measured_share": round(sum(chosen[crate] for crate in seen) / total, 4) if total else None,
        "unequal": sorted(seen - equal, key=lambda crate: -chosen[crate]),
    }


# What is left of a step whose AnTT answer is kept


def spent(it, column=1):
    """Seconds of a step, on the processors (1) or by the clock (0): in AnTT, for the observer's hashing, and in all."""
    proving = hashing = 0
    for end in it["ends"] or it["handed"][-1:]:
        at = None
        for what, *ms in end["times"]:
            if what == "handed":
                at = ms[column]
            elif what == "hashed":
                hashing, at = hashing + ms[column] - at, ms[column]
            elif what == "answered":
                proving += ms[column] - at
    real, user, system = it["seconds"]
    return {"antt": proving / 1000, "hashing": hashing / 1000, "all": (user + system if column else real)}


def left(steps_done, column=1):
    """The share that stays: without the hashing, and with the observer's, which reads whole folders. The latter counts."""
    all_spent = [spent(it, column) for it in steps_done]
    total, hashing, proving = (sum(it[name] for it in all_spent) for name in ("all", "hashing", "antt"))
    if not total:
        return None
    return {
        "seconds": round(total - hashing, 1),
        "antt": round(proving, 1),
        "hashing": round(hashing, 1),
        "left": round((total - hashing - proving) / (total - hashing), 3),
        "with_hashing": round((total - proving) / (total - hashing), 3),
    }


def estimate(base, full):
    """The same over all crates with a theorem. A step that stopped is set against its time in the full run. That was another
    machine, so the factor between the two comes from the four that ran here in full. So does the time after AnTT's answer."""
    whole = {crate: it for (crate, step), it in {**base, **full}.items() if step == "theorem" and it["status"] == 0}
    if not all(crate in whole for crate in FOUR):
        return None
    ran = {crate: spent(it) for crate, it in whole.items()}
    large = sum(ran[crate]["all"] - ran[crate]["hashing"] for crate in FOUR)
    factor = statistics.median((ran[crate]["all"] - ran[crate]["hashing"]) / CRATES[crate]["theorem"] for crate in FOUR)
    tail = sum(tail_of(whole[crate]) for crate in FOUR) / large
    stopped = {
        crate: spent(it)["all"]
        for (crate, step), it in base.items()
        if step == "theorem" and it["status"] == STOPPED and crate not in whole and CRATES[crate].get("theorem")
    }
    as_whole = {crate: CRATES[crate]["theorem"] * factor for crate in stopped}
    stays = sum(it["all"] - it["antt"] for it in ran.values()) + sum(stopped[crate] + tail * as_whole[crate] for crate in stopped)
    total = sum(it["all"] - it["hashing"] for it in ran.values()) + sum(as_whole.values())
    return {
        "machine_factor": round(factor, 3),
        "in_full": len(ran),
        "stopped": len(stopped),
        "seconds": round(total),
        "after_antt": round(tail, 3),
        "left": round(stays / total, 3),
    }


def tail_of(it):
    """Processor-seconds after AnTT's last answer."""
    answered = [ms[1] for end in it["ends"] for what, *ms in end["times"] if what == "answered"]
    return it["seconds"][1] + it["seconds"][2] - (answered[-1] / 1000 if answered else 0)


# The controls


def control(name, before, after):
    """Whether each step that the control changes has another sum, and where that shows."""
    found = {}
    for key, part in CONTROLS[name].items():
        if key not in before or key not in after:
            found[" ".join(key)] = {"ok": False, "why": "it didn't run"}
            continue
        parts = differs(before[key], after[key])
        found[" ".join(key)] = {"ok": bool(parts), "parts": parts, "as_expected": bool(parts) and part in parts}
    return found


def repeated(before, after):
    """The same compiler with the same sources has to hand over the same. Returns each step's differing parts."""
    return {
        " ".join(key): {"ok": not parts, **({"parts": parts, "rows": rows(before[key], after[key])} if parts else {})}
        for key in sorted(before.keys() & after.keys())
        for parts in [differs(before[key], after[key])]
    }


def surroundings(all_steps):
    """What has to hold for every step: no variable of AnTT's is set, and an interface's own hash goes with one content only."""
    problems, contents, seen = [], {}, set()
    for it in all_steps:
        if it["output"] in seen:
            problems.append(f"{it['output']} was made twice")
        seen.add(it["output"])
        if it["cannot"]:
            problems.append(f"{it['output']}: {it['cannot'][0]}")
        elif it["status"] not in (0, STOPPED):
            problems.append(f"{it['output']} ended with {it['status']}")
        elif not it["handed"] and (it["status"] or CRATES.get(it["crate"], {}).get(it["step"], 0) >= 1):
            problems.append(f"{it['output']} handed over nothing")
        for record in it["handed"]:
            if tuple(record["parts"]) != PARTS or record["sum"] != sum_of(record["parts"]):
                problems.append(f"{it['output']}: a sum that isn't that of its parts")
            problems += [f"{it['output']} has {name}" for name in record["environment"] if name.startswith("ANTT")]
            for _, stated, again, *_ in record["interfaces"]:
                if contents.setdefault(stated, again) != again:
                    problems.append(f"{it['output']}: two contents for the interface {stated}")
    return sorted(set(problems))


# What AnTT opens

PATH = re.compile(r'(?:(?:AT_FDCWD|\d+)<([^>]*)>, )?"((?:[^"\\]|\\.)*)"')


def opened(trace, record):
    """The paths that a step names between the moment AnTT begins and its answer: how many in each place that the sum covers or
    that limits.json lists, and those that are in neither."""
    here = record["places"]["here"]
    known = {
        "checked files, hashed": [row[0] for row in record["caches"]],
        "logic, hashed": [row[1] for row in record["folders"]],
        "own cache": [record["places"]["cache"]],
        **LIMITS["opened"],
    }
    known = {kind: [os.path.normpath(os.path.join(here, path)) for path in paths] for kind, paths in known.items()}
    counts, others, inside = dict.fromkeys(known, 0), set(), False
    for line in trace:
        if '"/rattled-antt-begins"' in line or '"/rattled-antt-is-done"' in line:
            inside = "begins" in line
            continue
        if not inside:
            continue
        paths = PATH.findall(line)
        for folder, name in paths[:1] if " readlink" in line else paths:
            path = os.path.normpath(os.path.join(folder or here, name))
            kind = next(
                (kind for kind, all_known in known.items() if any(path == it or path.startswith(it + "/") for it in all_known)),
                None,
            )
            if kind:
                counts[kind] += 1
            else:
                others.add(path)
    return {"known": counts, "others": sorted(others)}


# All together


def report(data, files):
    """`data` has the steps of each call by its label, and `files` each compiler's hashes, as run.py keeps them."""
    calls = {label: by_step(its) for label, its in data.items()}
    base = calls.get("ahead", {}) | calls.get("base", {})  # a few crates went ahead of all others
    full = {key: it for label, its in calls.items() if label.startswith("full") for key, it in its.items() if key[1] == "theorem"}
    out = {"problems": [f"{label}: {it}" for label, its in data.items() for it in surroundings(its)]}

    controls = {name: control(name, base, calls[name]) for name in CONTROLS if name in calls}
    controls |= {
        name: repeated(base, calls[name]) for name in ("ahead-again", "again", "threads", "changed-again") if name in calls
    }
    if full:
        controls["in-full"] = repeated(base, full)
    out["controls"] = controls
    failed = sorted(name for name, its in controls.items() if not all(it["ok"] for it in its.values()))
    absent = sorted(
        {*CONTROLS, "ahead-again", "again", "threads", "in-full"} - controls.keys()
        | {name for name, its in controls.items() if not its}
    )
    out["failed_controls"], out["controls_not_run"] = failed, absent

    pairs = {}
    for arm in ("typeck", "facade"):
        if arm in calls:
            found = compare({**base, **full}, calls[arm])
            among = None if arm == "typeck" else set(WEIGHTS["below_the_four"])
            pairs[arm] = {
                "steps": {step: share(found, step, among) for step in STEPS},
                "differences": {key: it for key, it in found.items() if not it["equal"] or it.get("after")},
                "equal_input_other_result": [key for key, it in found.items() if it["equal"] and it.get("same_result") is False],
                "equal_input_same_result": sum(it["equal"] and it.get("same_result") is True for it in found.values()),
            }
    out["pairs"] = pairs
    out["files"] = {
        arm: other_files({**files.get("base", {}), **files.get("full", {})}, files[arm], arm == "typeck")
        for arm in ("typeck", "facade", "plain")
        if arm in files
    }

    done = {
        "theorem": [it for key, it in sorted(full.items())],
        "contracts": [it for (_, step), it in sorted(base.items()) if step == "contracts" and it["status"] == 0],
    }
    out["left"] = {step: {"processors": left(its), "clock": left(its, 0)} for step, its in done.items() if its}
    out["left"]["each"] = {it["crate"]: {"processors": left([it]), "clock": left([it], 0)} for it in done["theorem"]}
    out["left"]["all_theorems"] = estimate(base, full)
    out["verdict"] = verdict(out)
    return out


def other_files(base, arm, other_sources):
    """The files of both that differ. The compiler of other sources has another name, which is each file's first line."""
    both = base.keys() & arm.keys()
    names = sorted(name for name in both if base[name][other_sources] != arm[name][other_sources])
    return {
        "compared": len(both),
        "differ": len(names),
        "in": sorted({re.sub(r"\.(contracts|theorem|typing)\b.*", "", name) for name in names}),
    }


def verdict(out):
    """By the conditions that were in the commit before the run."""
    stop, said = LIMITS["stop"], {}
    if out["failed_controls"]:
        said["controls"] = "failed, so the sums below show nothing: " + ", ".join(out["failed_controls"])
    pair = out["pairs"].get("typeck")
    if pair:
        equal = pair["steps"]["theorem"]["equal_share"]
        said["same image"] = "go on" if equal >= stop["least_equal_share_of_theorem_time"] else "stop"
    else:
        said["same image"] = "not measured"
    pair = out["pairs"].get("facade")
    if pair:
        its = pair["steps"]
        if any(it["measured"] > it["equal"] for it in its.values()):
            said["another image"] = "fails"
        elif any(its[step]["measured"] < its[step]["crates"] for step in ("contracts", "theorem")):
            said["another image"] = "unclear: not every crate was measured"
        else:
            said["another image"] = "go on"
    else:
        said["another image"] = "not measured"
    measured, all_theorems = out["left"].get("theorem"), out["left"]["all_theorems"]
    if measured and len(out["left"]["each"]) == len(FOUR):
        most = stop["most_left_of_a_step"]
        said["what is left"] = "stop" if measured["processors"]["with_hashing"] > most else "go on"
        if said["what is left"] == "go on" and all_theorems and (all_theorems["left"] or 0) > most:
            said["what is left"] = "unclear: the four are below the limit, the estimate for all is above it"
    else:
        said["what is left"] = "not measured"
    return said


def load(folder):
    found = {}
    for path in sorted(Path(folder, "steps").glob("*.jsonl.gz")):
        with gzip.open(path, "rt") as lines:
            found[path.name.removesuffix(".jsonl.gz")] = [json.loads(line) for line in lines]
    return found


def hashes(folder):
    found = {}
    for path in sorted(Path(folder, "files").glob("*.json.gz")):
        with gzip.open(path, "rt") as stream:
            found[path.name.removesuffix(".json.gz")] = json.load(stream)
    return found


def main():
    folder = Path(sys.argv[1])
    out = report(load(folder), hashes(folder))
    for name in ("ended", "calls", "opened", "compilers"):
        path = folder / f"{name}.json"
        out[name] = json.loads(path.read_text()) if path.exists() else None
    (folder / "report.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    short = {name: out[name] for name in ("verdict", "ended", "failed_controls", "controls_not_run", "left", "files")}
    short["problems"] = out["problems"][:20]
    short["pairs"] = {
        arm: {
            "steps": it["steps"],
            "equal_input_other_result": it["equal_input_other_result"][:20],
            "equal_input_same_result": it["equal_input_same_result"],
        }
        for arm, it in out["pairs"].items()
    }
    traced = out["opened"] or {}
    short["traced"] = f"{len(traced)} of {len(LIMITS['traced']) * len(STEPS)} steps"
    short["opened_and_in_no_sum"] = (
        sorted({path for it in traced.values() for path in it["others"]}) if traced else "nobody has seen"
    )
    print(json.dumps(short, indent=1, ensure_ascii=False))
    sys.exit(bool(out["problems"] or out["failed_controls"] or out["controls_not_run"]))


if __name__ == "__main__":
    main()
