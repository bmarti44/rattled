#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""audit.py TIMES: what the steps say that they hand to AnTT, compared between the trial's compilers, and judged by limits.json.

It reads what trial/run.py kept, also of a run that stopped early. Whatever is missing counts as unequal. It fails, whatever the
shares are, if a control fails, if a part is missing or if anything shows that the sum misses an input: see `failures`.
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
KNOWN = json.loads((HERE / "known.json").read_text())
CRATES, BELOW = WEIGHTS["crates"], WEIGHTS["below_the_four"]
MINUTES = LIMITS["minutes"]  # by call, in their order
STEPS = ("contracts", "theorem", "typing")
PARTS = ("prover", "roots", "layout", "logic", "libraries", "limits", "below", "own cache", "tables", "carry", "options")
ON_THE_DISK = ("logic", "below", "own cache")  # what these stand for are files. All else would be in the question itself.
STOPPED = 87  # how a step ends that was told to stop where AnTT would begin

CORE, STD, RESOLVE = "library/core:core", "library/std:std", "compiler/resolve:resolve"
SIMPLIFY = "compiler/backend/codegen/optimizing/passes/simplify:simplify"
FOUR = (CORE, STD, RESOLVE, SIMPLIFY)
HEADER, ORDER = "compiler/cli/header:file_header", "compiler/backend/codegen/optimizing/passes/order:block_order"
LAYOUT = "compiler/backend/codegen/optimizing/x86/layout:x64_layout"  # it reads the contracts of ORDER

SMALL = [crate for crate, it in CRATES.items() if it.get("theorem", 0) < LIMITS["in_full_below_s"]]
AHEAD = [ORDER, LAYOUT, *LIMITS["traced"]]
AGAIN = [HEADER, ORDER, LAYOUT, *LIMITS["again"]]
# The compilers of other sources beside the first, each with the crates that it does.
PAIRS = {"typeck": list(CRATES), "pool": BELOW}

# What each control has to change: the steps whose sum has to be another one, each with the parts where that has to show.
CONTROLS = {
    "limit": {(HEADER, "theorem"): {"limits"}, (LAYOUT, "theorem"): {"limits"}},
    "clause": {
        (ORDER, "contracts"): {"libraries"},
        (ORDER, "theorem"): {"below"},
        (LAYOUT, "contracts"): {"below"},
        (LAYOUT, "theorem"): {"below"},
    },
    "option": {(HEADER, "contracts"): {"layout"}, (HEADER, "theorem"): {"layout"}},
    "file": {(HEADER, "contracts"): {"roots", "libraries", "options"}, (HEADER, "theorem"): {"below"}},
    "dependency": {
        (HEADER, "contracts"): {"roots", "layout", "below", "tables", "carry", "options"},
        (HEADER, "theorem"): {"layout", "below", "tables", "carry", "options"},
    },
    "proof": {(HEADER, "theorem"): {"libraries"}},
    "logic": {(HEADER, "contracts"): {"logic"}, (HEADER, "theorem"): {"logic"}},
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def expected(crates, steps=STEPS):
    """The steps that a call has to run for these crates. Typing waits for the whole theorem, which only the small ones have. Of a
    crate that isn't on the list, since only others need it, the contracts are all that is ever made."""
    return {
        (crate, step)
        for crate in crates
        for step in steps
        if step in CRATES.get(crate, ("contracts",)) and (step != "typing" or crate in SMALL)
    }


# What the first compiler does twice, by call. What it does again because of a pair goes by the pair, see `to_do_again`.
REPEATS = {"ahead-again": expected(AHEAD), "again": expected(AGAIN), "threads": expected(AGAIN, ("theorem",))}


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
    """What came out, but for when and where: that it was accepted or not, and the sums of all that AnTT gave back."""
    return [{name: value for name, value in end.items() if name not in ("pid", "words", "times")} for end in it["ends"]]


def by_output(files):
    """The files of each step. Their names begin with that of its own file, also those of AnTT's folder."""
    found = {}
    for name, sums in files.items():
        output = re.match(r".*?\.(?:contracts|theorem|typing)(?=\.|$)", name)[0]
        found.setdefault(output, {})[name] = sums
    return found


def results(one, other, files, other_files, other_sources=False):
    """Whether two runs of a step came to the same: by AnTT's answer, and by all files that the step wrote, as `by_output` has them.
    Between two compilers of other sources the step's own file counts without its first line, which names the compiler. A step that
    was told to stop has neither. One that broke off has no answer, which is another one than any."""
    found, path = {}, one["output"]
    if STOPPED not in (one["status"], other["status"]) and (one["handed"] or other["handed"]):
        found["same_result"] = result(one) == result(other)
    if path in files and path in other_files:
        a, b = ({name: sums[other_sources] for name, sums in it[path].items()} for it in (files, other_files))
        found["same_files"] = a == b
        if a != b:
            found["other_files"] = sorted(name for name in a.keys() | b.keys() if a.get(name) != b.get(name))[:5]
    return found


def compare(one, other, files, other_files):
    """The steps of two compilers of other sources, by crate and step. `files` has the hashes of all that each has written."""
    found, files, other_files = {}, by_output(files), by_output(other_files)
    for key in sorted(one.keys() & other.keys()):
        a, b = one[key], other[key]
        parts = differs(a, b)
        row = found[" ".join(key)] = {"equal": parts is None, **results(a, b, files, other_files, other_sources=True)}
        if parts:
            row.update(parts=parts, rows=rows(a, b))
        if a["handed"] and b["handed"] and beside(a, b):
            row["after"] = beside(a, b)
    return found


def is_strange(row):
    """Equal input, and AnTT gave something else. So the sum misses an input, or the answer goes by chance. This is what may never
    happen if an answer is to be kept. If a file differs under the same answer, that is the compiler's part in it."""
    return row["equal"] and row.get("same_result") is False


def to_do_again(arm, found):
    """The crates of a pair that the first compiler does again: the quickest of those with a strange step, to tell a missed input
    from chance. And where typeck's sums differ, the largest theorems of those. In the other pair chance can't look like the change:
    for each crate whose sums were equal in the pair with typeck, two processes have already given the same."""
    strange, other = (
        {key.split(" ")[0] for key, it in found.items() if what(it)} for what in (is_strange, lambda it: not it["equal"])
    )
    time = {crate: CRATES.get(crate, {}).get("theorem", 0) for crate in strange | other}
    most = LIMITS["most_done_again"]
    again = sorted(strange, key=lambda crate: (time[crate], crate))[:most]
    if arm == "typeck":
        again += sorted(other - set(again), key=lambda crate: (-time[crate], crate))[:most]
    return again


def known(arm, key):
    """Whether two full runs, one with a pair's change and one without, had the same file in this step. None if nobody knows, as for
    every crate that the pair leaves out."""
    crate, step = key.split(" ")
    if crate not in PAIRS[arm] or step not in CRATES[crate] or key in KNOWN[arm]["unknown"]:
        return None
    return key not in KNOWN[arm]["other"]


def beside_the_runs(arm, found):
    """Each step where the sums and the files of the full runs disagree, by what that means."""
    files = {key: known(arm, key) for key in found}
    same_sum = [key for key, it in found.items() if files[key] is False and it["equal"]]
    # Of these both compilers' answers or the input of the work after AnTT are here, and explain it.
    explained = [key for key in same_sum if found[key].get("same_result") is True or "after" in found[key]]
    return {
        "agree": sum(files[key] == it["equal"] for key, it in found.items()),
        "nobody_knows": sum(it is None for it in files.values()),
        # A key would take less than it could, or the crate has changed since those runs.
        "other_sum_same_file": sorted(key for key, it in found.items() if files[key] is True and not it["equal"]),
        # The sum misses something.
        "same_sum_other_file": sorted(set(same_sum) - set(explained)),
        "same_sum_other_file_explained": sorted(explained),
    }


def share(pair, step, among=None):
    """How much of a step's time in the full run belongs to crates with equal input. The time is the whole crate's."""
    chosen = {crate: it[step] for crate, it in CRATES.items() if step in it and (among is None or crate in among)}
    seen = {crate: pair[f"{crate} {step}"] for crate in chosen if f"{crate} {step}" in pair}
    equal = {crate for crate, row in seen.items() if row["equal"]}
    total = sum(chosen.values())

    def part(crates):
        return round(sum(chosen[crate] for crate in crates) / total, 3) if total else None

    return {
        "crates": len(chosen),
        "measured": len(seen),
        "equal": len(equal),
        "seconds": round(total),
        "equal_share": part(equal),
        # What the facade returns goes by the part `after` too. So this much could be taken if that is what is kept.
        "with_after_share": part(crate for crate in equal if "after" not in seen[crate]),
        "measured_share": part(seen),
        "unequal": sorted(seen.keys() - equal, key=lambda crate: -chosen[crate]),
        "not_measured": sorted(chosen.keys() - seen.keys(), key=lambda crate: -chosen[crate]) if seen else "none of them",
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


def estimate(own):
    """The same over all crates with a theorem. A step that stopped is set against its time in the full run. That was another
    machine, so the factor between the two comes from the four that ran here in full. So does the time after AnTT's answer."""
    whole = {crate: it for (crate, step), it in own.items() if step == "theorem" and has_passed(it)}
    if not all(crate in whole for crate in FOUR):
        return None
    ran = {crate: spent(it) for crate, it in whole.items()}
    large = sum(ran[crate]["all"] - ran[crate]["hashing"] for crate in FOUR)
    factor = statistics.median((ran[crate]["all"] - ran[crate]["hashing"]) / CRATES[crate]["theorem"] for crate in FOUR)
    tail = sum(tail_of(whole[crate]) for crate in FOUR) / large
    stopped = {
        crate: spent(it)["all"]
        for (crate, step), it in own.items()
        if step == "theorem" and it["status"] == STOPPED and CRATES.get(crate, {}).get("theorem")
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


# How large a question is


def sizes(steps_done):
    """By step, the bytes that the question itself would hold, and those of the files that it names. For a generated module's terms
    they are as many as the module's own sum is made of. Messages alone read the tables."""
    found = {}
    for it in steps_done:
        for record in it["handed"][:1]:
            named = sum(record["bytes"][part] for part in ON_THE_DISK)
            own = sum(record["bytes"].values()) - named + record["terms"]
            found.setdefault(it["step"], []).append((own, record["bytes"]["tables"], record["terms"], named, it["crate"]))
    return {
        step: {
            "questions": len(all_rows),
            "in_all": sum(row[0] for row in all_rows),
            "of_that_tables": sum(row[1] for row in all_rows),
            "of_that_terms": sum(row[2] for row in all_rows),
            "in_the_middle": statistics.median(row[0] for row in all_rows),
            "largest": [[row[4], row[0]] for row in sorted(all_rows, reverse=True)[:6]],
            "files_in_the_middle": statistics.median(row[3] for row in all_rows),
        }
        for step, all_rows in sorted(found.items())
    }


# The controls


def control(name, before, after):
    """Whether each step that the control changes has another sum, and in each part where that has to show."""
    found = {}
    for key, wanted in CONTROLS[name].items():
        if key not in before or key not in after:
            found[" ".join(key)] = {"ok": False, "why": "it didn't run"}
            continue
        parts = differs(before[key], after[key]) or []
        found[" ".join(key)] = {"ok": wanted <= set(parts), "moved": parts, "stayed": sorted(wanted - set(parts))}
    return found


def repeated(before, after, steps, files=None, files_after=None):
    """The same compiler with the same sources has to hand over the same, in each of these steps. Says too whether it came to the
    same. That fails no control, since the sums stand, but it fails the trial."""
    found, files, files_after = {}, by_output(files or {}), by_output(files_after or {})
    for key in sorted(steps):
        if key not in before or key not in after:
            found[" ".join(key)] = {"ok": False, "why": "it didn't run twice"}
            continue
        a, b = before[key], after[key]
        parts = differs(a, b)
        found[" ".join(key)] = {"ok": not parts, **results(a, b, files, files_after)}
        if parts:
            found[" ".join(key)] |= {"parts": parts, "rows": rows(a, b)}
    return found


def lacks_steps(its):
    return not its or any("why" in it for it in its.values())


def has_failed(its):
    return any(not it["ok"] and "why" not in it for it in its.values())


def shown(controls):
    """Each part with the controls that moved it. Of a part that none moved nobody has seen that it counts."""
    moved = {part: [] for part in PARTS}
    for name in CONTROLS:
        for part in {part for it in controls.get(name, {}).values() for part in it.get("moved", [])} & moved.keys():
            moved[part].append(name)
    return {
        "moved_by": {part: names for part, names in moved.items() if names},
        "not_shown": [part for part, names in moved.items() if not names],
    }


def surroundings(all_steps):
    """What has to hold for every step: one that stops has handed over once, no part is empty, no variable of AnTT's is set, an
    interface's own hash goes with one content only, and there is one prover."""
    problems, contents, seen = [], {}, set()
    provers = {record["prover"] for it in all_steps for record in it["handed"]}
    if len(provers) > 1:
        problems.append(f"{len(provers)} names of the prover: {sorted(provers)}")
    for it in all_steps:
        if it["output"] in seen:
            problems.append(f"{it['output']} was made twice")
        seen.add(it["output"])
        if it["cannot"]:
            problems.append(f"{it['output']}: {it['cannot'][0]}")
        elif it["status"] not in (0, STOPPED):
            problems.append(f"{it['output']} ended with {it['status']}")
        elif it["status"] == STOPPED and (len(it["handed"]), len(it["ends"])) != (1, 0):
            problems.append(f"{it['output']} stopped after it had handed over {len(it['handed'])} times")
        elif not it["handed"] and CRATES.get(it["crate"], {}).get(it["step"], 0) >= 1:
            problems.append(f"{it['output']} handed over nothing")
        for record in it["handed"]:
            if tuple(record["parts"]) != PARTS or record["sum"] != sum_of(record["parts"]):
                problems.append(f"{it['output']}: a sum that isn't that of its parts")
            empty = [part for part in PARTS if not record["bytes"].get(part)]
            if empty:
                problems.append(f"{it['output']}: nothing went into {', '.join(empty)}")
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
    """`data` has the steps of each call by its label, and `files` each call's hashes, as run.py keeps them."""
    calls = {label: by_step(its) for label, its in data.items()}
    ahead = calls.get("ahead", {})  # a few crates went ahead of all others
    own = calls.get("base", {}) | ahead
    full = {key: it for label, its in calls.items() if label.startswith("full-") for key, it in its.items()}
    own |= full
    out = {"problems": [f"{label}: {it}" for label, its in data.items() for it in surroundings(its)]}

    controls = {name: control(name, own, calls[name]) for name in CONTROLS if name in calls}
    for name, steps_twice in REPEATS.items():
        if name in calls:
            first = files.get("ahead" if name == "ahead-again" else "base", {})
            controls[name] = repeated(own, calls[name], steps_twice, first, files.get(name))
    again = ahead.keys() & calls.get("base", {}).keys()
    if again:  # what the edits of the controls had changed was made once more after them
        controls["after-the-edits"] = repeated(ahead, calls["base"], again, files.get("ahead"), files.get("base"))

    pairs = {}
    for arm, among in PAIRS.items():
        if arm not in calls:
            continue
        found, name = compare(own, calls[arm], files.get("base", {}), files.get(arm, {})), f"{arm}-again"
        crates = to_do_again(arm, found)
        if crates:
            controls[name] = repeated(own, calls.get(name, {}), expected(crates), files.get("base"), files.get(name))
        pairs[arm] = {
            "steps": {step: share(found, step, among) for step in STEPS},
            # Of the crates that a pair leaves out nobody has looked, so they count as unequal here.
            "among_all_crates": {
                step: {name: it for name, it in share(found, step).items() if name.endswith("share")} for step in STEPS
            },
            "by_the_files_of_full_runs": {"runs": KNOWN[arm]["runs"], **KNOWN[arm]["shares"]},
            "beside_them": beside_the_runs(arm, found),
            "not_run": sorted({" ".join(key) for key in expected(among)} - found.keys()),
            "differences": {key: it for key, it in found.items() if not it["equal"] or it.get("after")},
            "equal_input_other_result": {
                key: why_strange(controls.get(name, {}).get(key)) for key, it in found.items() if is_strange(it)
            },
            "equal_input_same_result": sum(it["equal"] and it.get("same_result") is True for it in found.values()),
            "same_result_other_file": sorted(
                key for key, it in found.items() if it.get("same_result") and it.get("same_files") is False
            ),
        }
    out["pairs"] = pairs
    out["plain"] = other_files(files.get("base", {}), files["plain"]) if "plain" in files else None

    out["controls"], out["parts"] = controls, shown(controls)
    out["failed_controls"] = sorted(name for name, its in controls.items() if has_failed(its))
    out["controls_not_run"] = sorted(
        {*CONTROLS, *REPEATS} - controls.keys() | {name for name, its in controls.items() if lacks_steps(its)}
    )
    out["same_compiler_other_result"] = sorted(
        f"{name}: {key}"
        for name, its in controls.items()
        if name not in CONTROLS
        for key, it in its.items()
        if it["ok"] and False in (it.get("same_result"), it.get("same_files"))
    )

    theorems = {crate: it for (crate, step), it in sorted(full.items()) if step == "theorem" and has_passed(it)}
    contracts = [it for (_, step), it in sorted(own.items()) if step == "contracts" and has_passed(it)]
    done = {"theorem": list(theorems.values()), "contracts": contracts}
    out["left"] = {step: {"processors": left(its), "clock": left(its, 0)} for step, its in done.items() if its}
    out["left"]["each"] = {crate: {"processors": left([it]), "clock": left([it], 0)} for crate, it in theorems.items()}
    out["left"]["all_theorems"] = estimate(own)
    out["sizes"] = sizes(own.values())
    out["failures"], out["missing"] = failures(out), missing(out)
    out["verdict"] = verdict(out)
    return out


def has_passed(it):
    """Whether a step ran to its end and AnTT accepted all of it. Only then its time says what a proof costs."""
    return it["status"] == 0 and bool(it["ends"]) and all(end["accepted"] for end in it["ends"])


def why_strange(row):
    """What it means that a pair's step had equal input and another result, by what the first compiler gave the second time."""
    if not row or "same_result" not in row or not row["ok"]:
        return "the first compiler hasn't done it again"
    return "the first compiler gave its own result again, so the sum misses an input" if row["same_result"] else "it goes by chance"


def other_files(base, arm):
    """The files of both that differ."""
    both = base.keys() & arm.keys()
    names = sorted(name for name in both if base[name][0] != arm[name][0])
    return {
        "compared": len(both),
        "differ": len(names),
        "in": sorted({re.sub(r"\.(contracts|theorem|typing)\b.*", "", name) for name in names}),
    }


def failures(out):
    """All that must not be. A share is never among it."""
    found = [f"a problem: {it}" for it in out["problems"]]
    found += [f"the control {name} failed" for name in out["failed_controls"]]
    for arm, pair in out["pairs"].items():
        found += [f"{arm}: equal input, another result: {key}: {why}" for key, why in pair["equal_input_other_result"].items()]
        found += [
            f"{arm}: the same sum, but two full runs had other files: {key}" for key in pair["beside_them"]["same_sum_other_file"]
        ]
    found += [f"the same compiler, the same input, another result: {it}" for it in out["same_compiler_other_result"]]
    if out["plain"] and out["plain"]["differ"]:
        found.append(f"the ordinary compiler wrote other files: {', '.join(out['plain']['in'][:12])}")
    return found


def missing(out):
    """What nobody has seen, because the run ended early or a step failed."""
    found = [f"the control {name}" for name in out["controls_not_run"]]
    found += [f"{crate} in full" for crate in FOUR if crate not in out["left"]["each"]]
    for arm in PAIRS:
        lacks = out["pairs"][arm]["not_run"] if arm in out["pairs"] else ["all"]
        if lacks:
            found.append(f"the pair with {arm}: {', '.join(lacks[:3])}{f' and {len(lacks) - 3} more' if len(lacks) > 3 else ''}")
    if not out["plain"] or not out["plain"]["compared"]:
        found.append("the ordinary compiler's files")
    return found


def verdict(out):
    """By the conditions that were in the commit before the run."""
    if out["failures"]:
        said = {"the input": "fails"}
    elif out["missing"]:
        said = {"the input": "not complete"}
    else:
        said = {"the input": "nothing shows that the sum misses one"}
    measured, all_theorems, most = out["left"].get("theorem"), out["left"]["all_theorems"], LIMITS["stop"]["most_left_of_a_step"]
    if not measured or len(out["left"]["each"]) < len(FOUR):
        said["what is left"] = "not measured"
    elif measured["processors"]["with_hashing"] > most:
        said["what is left"] = "stop"
    elif all_theorems and all_theorems["left"] > most:
        said["what is left"] = "unclear: the four are below the limit, the estimate for all is above it"
    else:
        said["what is left"] = "go on"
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
    names = ("verdict", "missing", "ended", "failed_controls", "parts", "left", "sizes", "plain")
    short = {name: out[name] for name in names}
    short["failures"] = [f"{len(out['failures'])} in all", *out["failures"][:30]]
    short["pairs"] = {
        arm: {name: len(it) if name == "differences" else it for name, it in pair.items()} for arm, pair in out["pairs"].items()
    }
    traced = out["opened"] or {}
    short["traced"] = f"{len(traced)} of {len(LIMITS['traced']) * len(STEPS)} steps"
    short["opened_and_in_no_sum"] = (
        sorted({path for it in traced.values() for path in it["others"]}) if traced else "nobody has seen"
    )
    print(json.dumps(short, indent=1, ensure_ascii=False))
    sys.exit(bool(out["failures"] or out["missing"]))


if __name__ == "__main__":
    main()
