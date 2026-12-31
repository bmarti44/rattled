#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What cost the most processor time in a run of all tests, over all its jobs, and what the processors of each job did.

    costs.py FOLDER [JOBS]    FOLDER has a folder for each job's results. JOBS has a line for each job, as GitHub lists it

It writes costs.json, with everything, and prints a table that also goes to the run's page. It decides nothing: a file that is
missing, damaged or cut off is named below the table, and what it would have said is missing or in the line `unexplained`.

A job's ledgers (ledger.py) give the time of each step, test and program. For a job without one, as in runs before there were
ledgers, it takes what Bazel measured for each kind of step, and splits that between the steps: each gets what proof_costs.py saw
of it, and of the rest a part by how long it ran. For the kinds that Bazel measures, those add up to Bazel's own figure.

If the run's proof steps said where their time went (--proof-times=on), times-NAME.log.gz of each job has that, and a table adds it
up over all steps of the run by family of declarations and phase (proof_ranking.py). Another sets it beside the ledger: what those
steps used before, beside and after the declarations. Such a cost can be large in sum and yet too small in each step to be seen.

Processor time isn't elapsed time: a step that uses three processors for a minute costs three processor minutes. Jobs run
beside each other, so the sum of their minutes says what they cost and not how long the run took.
"""

import gzip
import json
import os
import re
import sys
import zlib
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import proof_ranking
import proof_tactics

MOST, INSIDE = 30, 12  # rows of the ranking, and of what ran inside a test
TIMED = "variants-time-v1"
STEP = re.compile(r"(?:Checking|Running) the ([\w-]+?)(?: step)? of //([^:]*):(\S+)")
JOBS = (  # an artifact's name, and GitHub's for the job that kept it
    (r"part-(\w+)", r"test (\1)"),
    (r"first", r"test (1)"),  # what a merge waits for, on the large machine
    (r"arm64-(.+)-(\w+)", r"arm64 (\1, \2 loads)"),
    (r"costs-antt-(\w+)", r"antt (\1)"),
    (r"costs-(.+)", r"\1"),
)
ON_GITHUB = 4  # processors, for a run without ledgers


# ---- What a job left


def unpacked(file):
    """The text, and whether it is all there. A job whose disk is full leaves half a file."""
    unpacking = zlib.decompressobj(31)
    text = unpacking.decompress(file.read_bytes()).decode(errors="replace")
    return text, unpacking.eof


def events(file):
    """When Bazel began, its profile's events, and whether the file is whole."""
    text, whole = unpacked(file)
    if whole:
        profile = json.loads(text)
        return profile["otherData"]["profile_start_ts"] / 1000, profile["traceEvents"], True
    began = re.search(r'"profile_start_ts": ?(\d+)', text)
    start, end = text.index("[", text.index('"traceEvents"')), text.rindex("},\n")
    return int(began[1]) / 1000, json.loads(text[start : end + 1] + "]"), False


def actions(found):
    """What Bazel ran: the kind, the name, and the seconds that its command took."""
    runs = defaultdict(list)
    for event in found:
        # A test outside the sandbox has no subprocess.run.
        ran = event.get("ph") == "X" and event["name"] == "subprocess.run"
        if ran or event.get("cat") == "Local execution process wall time":
            runs[event["tid"]].append((event["ts"], event["dur"]))
    for each in runs.values():
        each.sort()
    for event in found:
        if event.get("cat") == "action processing" and event.get("ph") == "X":
            run = runs[event["tid"]]
            first, last = bisect_right(run, (event["ts"], 0)), bisect_right(run, (event["ts"] + event["dur"], 0))
            if seconds := sum(length for _, length in run[first:last]) / 1e6:
                yield (event.get("args") or {}).get("mnemonic", "?"), event["name"], seconds


def made_by(kind, label):
    """The file that such a step makes, as the ledger calls it. For logic it is a folder."""
    package, _, name = label.removeprefix("//").partition(":")
    return f"{package}/{name}" + ("" if kind == "logic" else f".{kind}")


def counter(found, name, end):
    """What a counter of Bazel's said, one second after another: from, to, and the processor seconds."""
    said = sorted(
        (it["ts"] / 1e6, float(next(iter(it["args"].values())))) for it in found if it.get("ph") == "C" and it["name"] == name
    )
    # After a gap nobody knows what the machine did.
    return [(at, min(after, at + 5), value * (min(after, at + 5) - at)) for (at, value), (after, _) in pairwise([*said, (end, 0)])]


def waits(found):
    """From when to when at least one step that could have run waited for room, in seconds since Bazel began."""
    joined = []
    for start, end in sorted(
        (it["ts"] / 1e6, (it["ts"] + it["dur"]) / 1e6) for it in found if it.get("cat") == "action resource lock"
    ):
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(end, joined[-1][1])
        else:
            joined.append([start, end])
    return joined


def idle(series, waited, processors):
    """The processor seconds that nobody used, while a step waited and otherwise. Within a look they count by its length."""
    during = otherwise = 0.0
    starts = [start for start, _ in waited]
    for start, end, busy in series:
        free, overlap = max(0.0, processors * (end - start) - busy), 0.0
        for low, high in waited[max(0, bisect_right(starts, start) - 1) : bisect_right(starts, end)]:
            overlap += max(0.0, min(end, high) - max(start, low))
        part = overlap / (end - start) if end > start else 0
        during, otherwise = during + free * part, otherwise + free * (1 - part)
    return during, otherwise


class Command:
    """One command that a job ran under measure.py, and where its processor time went, in seconds."""

    def __init__(self, name, began, seconds, processors, busy):
        self.name, self.began, self.seconds, self.processors, self.busy = name, began, seconds, processors, busy
        self.items, self.others, self.kinds, self.inside = [], Counter(), {}, {}
        self.series, self.waited, self.ledger, self.profile, self.faults = [], [], False, False, (0, "")
        self.ran = defaultdict(list)  # by the file that a step made: the seconds of each, by the clock

    def known(self):
        return sum(seconds for *_, seconds in self.items) + sum(self.others.values())


def from_ledger(file):
    text, whole = unpacked(file)
    if not whole:
        raise ValueError("cut off")
    kept = json.loads(text)
    if kept["version"] != 1:
        raise ValueError(f"version {kept['version']}")
    it = Command(
        kept["name"], kept["began"], kept["seconds"], kept["processors"], kept["busy"] - kept["others"].pop("another job", 0)
    )
    it.items = [(name, kind or "other steps", number, seconds) for name, (number, seconds, kind) in kept["steps"].items()]
    it.items += [(label, "TestRunner", number, seconds) for label, (number, seconds, _) in kept["tests"].items()]
    it.items += [(name, "a program", number, seconds) for name, (number, seconds) in kept["programs"].items()]
    it.others, it.inside = Counter(kept["others"]), {label: inside for label, (_, _, inside) in kept["tests"].items()}
    count, last = kept.get("failed_looks", it.faults)
    it.ledger, it.faults, at = True, (int(count), str(last)), kept["began"]
    for after, busy in kept["looks"]:
        it.series.append((at, kept["began"] + after, busy))
        at = kept["began"] + after
    return it


def from_bazel(name, began, found, proofs):
    """The same without a ledger, from Bazel's profile and what proof_costs.py kept."""
    end = max((it["ts"] + it.get("dur", 0) for it in found if it.get("ph") == "X"), default=0) / 1e6
    series, own = counter(found, "CPU usage (total)", end), counter(found, "CPU usage (Bazel)", end)
    it = Command(name, began, end, ON_GITHUB, sum(busy for *_, busy in series) if series else None)
    it.series = [(began + start, began + stop, busy) for start, stop, busy in series]
    it.others["Bazel"] = sum(busy for *_, busy in own)
    if not proofs:
        return it
    measured = {kind: seconds for kind, (_, seconds) in proofs["kinds"].items() if seconds is not None}
    sampled = Counter()
    for output, seconds in proofs["steps"].items():
        sampled[re.sub(r"^bazel-out/[^/]+/bin/", "", output)] += seconds
    ran, rest, elapsed = [], Counter(measured), Counter()
    for kind, action, seconds in actions(found):
        if step := STEP.match(action):
            action = made_by(step[1], f"{step[2]}:{step[3]}")
        saw = sampled.pop(action, 0)  # two settings can have the same step, and the samples of both are together
        ran.append((action, kind, saw, seconds))
        rest[kind] -= saw
        elapsed[kind] += seconds
    for action, kind, saw, seconds in ran:
        it.items.append((action, kind, 1, saw + max(0, rest[kind]) * seconds / elapsed[kind]))
    for kind, seconds in rest.items():
        if seconds > 0 and not elapsed[kind]:
            it.items.append((f"{kind}, not in the profile", kind, 0, seconds))
    for output, seconds in sampled.items():  # Bazel gives no figure for some kinds
        if "Rattle" + output.rpartition(".")[2].title().replace("-", "") not in measured:
            it.items.append((output, "other steps", 1, seconds))
    for test, inside in proofs["tests"].items():
        if test.startswith("/_tmp/"):  # a test's own Bazel, which Bazel's figure for the test leaves out
            it.items.append((f"a Bazel inside a test, {test[6:14]}", "inside a test", 1, sum(inside.values())))
    return it


def job(folder, problems):
    """All commands that a job measured."""
    found, profiles = [], []

    def tried(read, file):
        try:
            return read(file)
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, zlib.error, EOFError) as error:
            problems.append(f"{folder.name}/{file.name} is no use: {str(error)[:100]}")
            return None

    for file in sorted(folder.glob("costs-*.json.gz")):
        found += filter(None, [tried(from_ledger, file)])
    for file in sorted(folder.glob("profile-*.gz")):
        if (read := tried(events, file)) is None:
            continue
        began, happened, whole = read
        if not whole:
            problems.append(f"{folder.name}/{file.name} is cut off")
        kept = folder / file.name.replace("profile-", "proofs-").replace(".gz", ".json.gz")
        proofs = tried(lambda file: json.loads(gzip.decompress(file.read_bytes())), kept) if kept.exists() else None
        profiles.append((file.name, began, happened, proofs))
    for name, began, happened, proofs in profiles:
        command = next((it for it in found if it.ledger and it.began - 5 <= began <= it.began + it.seconds), None)
        if not command:
            command = from_bazel(name.removesuffix(".gz"), began, happened, proofs)
            found.append(command)
            if not proofs:
                problems.append(f"{folder.name}/{name}: nothing says what each step used, so all of it is unexplained")
            elif command.busy is None:
                problems.append(f"{folder.name}/{name} doesn't say what the machine did")
        command.kinds, command.profile = proofs["kinds"] if proofs else {}, True
        command.waited = [(began + start, began + end) for start, end in waits(happened)]
        for _, action, seconds in actions(happened):
            if step := STEP.match(action):
                command.ran[made_by(step[1], f"{step[2]}:{step[3]}")].append(seconds)
    for command in found:
        count, last = command.faults
        if count:
            problems.append(f"{folder.name}: {count} looks of the ledger of {command.name} failed, the last with {last}")
        if not command.profile and any(kind not in ("a program", "TestRunner") for _, kind, *_ in command.items):
            problems.append(
                f"{folder.name}: no profile says when a step of {command.name} waited, so that counts as idle otherwise"
            )
    return found


# ---- The report


def ranking(jobs):
    """Each thing that ran, the costliest first."""
    items = {}
    for name, commands in jobs.items():
        for command in commands:
            for label, kind, number, seconds in command.items:
                item = items.setdefault((label, kind), {"what": label, "kind": kind, "seconds": 0, "made": 0, "jobs": set()})
                item["seconds"] += seconds
                item["made"] += number
                item["jobs"].add(name)
    for item in items.values():
        item["jobs"] = sorted(item["jobs"], key=lambda name: [int(it) if it.isdigit() else it for it in re.split(r"(\d+)", name)])
    return sorted(items.values(), key=lambda item: -item["seconds"])


def compared(jobs):
    """For each kind of step that Bazel measured, its seconds and ours, over the commands for which both are there."""
    found = defaultdict(lambda: [0.0, 0.0])
    for command in (it for commands in jobs.values() for it in commands if it.kinds):
        ours = Counter()
        for _, kind, _, seconds in command.items:
            ours[kind] += seconds
        for kind, (_, seconds) in command.kinds.items():
            if seconds:
                found[kind][0] += seconds
                found[kind][1] += ours[kind]
    return dict(sorted(found.items(), key=lambda it: -it[1][0]))


def inside(jobs):
    """What ran inside each test. The steps of one of its programs count together."""
    found = defaultdict(Counter)
    for command in (it for commands in jobs.values() for it in commands):
        for label, parts in command.inside.items():
            for name, seconds in parts.items():
                found[label][name.partition(": ")[0]] += seconds
    return found


def of_github(file, problems):
    """Each job's start, end and steps, in seconds, by the job's name."""

    def at(it):
        return [datetime.fromisoformat(it[key].replace("Z", "+00:00")).timestamp() for key in ("started_at", "completed_at")]

    try:
        listed = [json.loads(line) for line in file.read_text().splitlines()]
        done = [it for it in listed if it["conclusion"] not in (None, "skipped")]
        if not done:
            raise ValueError("it names no job that has ended")
        return {it["name"]: (*at(it), [(step["name"], *at(step)) for step in it["steps"] if step["completed_at"]]) for it in done}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        problems.append(f"What GitHub says about the jobs is no use: {str(error)[:100]}")
        return {}


def programs(folders, problems):
    """For each program of variants_test, what the test's own log says: the seconds of its steps, and how many of the checked
    modules it made or found there. The log begins each such line with TIMED.
    """
    found = {}
    for file in (it for folder in folders for it in sorted(folder.glob("variants-*.log"))):
        damaged = 0
        for line in file.read_text(errors="replace").splitlines():
            first, *words = line.split("\t")
            if first != TIMED or words[:1] not in (["program"], ["step"]):
                continue
            said = dict(word.partition("=")[::2] for word in words[1:])
            try:
                program = said["program"]
                if words[0] == "program":
                    more = {"elapsed": float(said["elapsed"])}
                else:
                    more = {
                        "seconds": float(said["user"]) + float(said["system"]),
                        "made": int(said["made"]),
                        "kept": int(said["kept"]),
                    }
            except (KeyError, ValueError):
                damaged += 1
                continue
            entry = found.setdefault(program, {"seconds": 0, "elapsed": 0, "made": 0, "kept": 0})
            for name, number in more.items():
                entry[name] += number
        if damaged:
            problems.append(f"{file.parent.name}/{file.name}: {damaged} lines about the time of a program are damaged")
    return dict(sorted(found.items(), key=lambda it: -it[1]["seconds"]))


def beside(steps, command, found):
    """Adds to `found`, by kind of step, what one command's proof steps used beside their declarations, in seconds.

    The ledger has a step's processor time, the profile how long its command took, and its own rows the rest. A step counts if all
    three saw it equally often. Outside AnTT's check most work is done by one thread, so a second there counts as one of a
    processor's. What is left was used in the check, but for no declaration.
    """
    used, said = {name: (number, seconds) for name, _, number, seconds in command.items}, defaultdict(list)
    for step in steps:
        said[step.kind, made_by(step.kind, step.name)].append(step)
    for (kind, name), each in said.items():
        number, seconds = used.get(name, (0, 0))
        sums = found.setdefault(kind, Counter())
        if not number == len(each) == len(command.ran.get(name, ())):
            sums["unmatched"] += len(each)
            continue
        inside = [max(sum(it.elapsed.values()), it.check) for it in each]
        sums["steps"] += number
        sums["processor"] += seconds
        sums["declarations"] += sum(sum(it.work.values()) for it in each)
        sums["phases"] += sum(inside) - sum(it.check for it in each)
        sums["around"] += max(0, sum(command.ran[name]) - sum(inside))
        sums["workers"] += sum(it.workers * it.check for it in each)


def of_proofs(folders, commands, problems):
    """What the proof steps of all jobs said of their time, added up. `commands` has those of each folder by name."""
    around = {}

    def steps():
        for file in (it for folder in folders for it in sorted(folder.glob("times-*.log.gz"))):
            name, wrong = f"{file.parent.name}/{file.name}", []
            try:
                text, whole = unpacked(file)
            except (OSError, zlib.error) as error:
                problems.append(f"{name} is no use: {str(error)[:100]}")
                continue
            found = list(proof_ranking.steps(text.splitlines(), wrong))
            command = commands.get((file.parent.name, file.name.removeprefix("times-").removesuffix(".log.gz")))
            if command and command.ledger:
                beside(found, command, around)
            yield from found
            problems.extend([f"{name} is cut off"] * (not whole))
            problems.extend(f"{name}: {it}" + f", {times} times" * (times > 1) for it, times in Counter(wrong).items())

    kept = proof_ranking.total(steps())
    kept["beside"] = {kind: {name: round(it, 1) for name, it in sums.items()} for kind, sums in around.items()}
    return kept


def called(folder):
    for artifact, name in JOBS:
        if re.fullmatch(artifact, folder):
            return re.sub(artifact, name, folder)
    return folder


def account(name, commands, said):
    """What a job's minutes went to, and what the processors did while its commands ran. The rest of the job isn't measured."""
    row = {"job": name, "minutes": None, "outside": None, "longest": "", "measured": bool(commands)}
    seconds = sum(it.seconds for it in commands)
    if said:
        start, end, steps = said
        row["minutes"], row["outside"] = (end - start) / 60, (end - start - seconds) / 60
        # GitHub gives whole seconds, and one step begins when the last ends. So a command's step is the last that had begun.
        own = {max((n for n, (_, a, _) in enumerate(steps) if a <= it.began + 1), default=None) for it in commands}
        rest = [(b - a, step) for n, (step, a, b) in enumerate(steps) if n not in own]
        if rest and max(rest)[0] >= 60:
            row["longest"] = f"{max(rest)[1]}, {max(rest)[0] / 60:.0f}"
    known = [it for it in commands if it.busy is not None]
    row["room"], row["busy"] = sum(it.seconds * it.processors for it in known) / 60, sum(it.busy for it in known) / 60
    row["unknown"] = sum(it.seconds * it.processors for it in commands if it.busy is None) / 60
    both = [idle(it.series, it.waited, it.processors) for it in known]
    row["waiting"], row["idle"] = (sum(it[n] for it in both) / 60 for n in (0, 1))
    return row


def report(folder, jobs_file=None):
    """All there is to know, for costs.json, and the lines for the page."""
    problems, github = [], {}
    if jobs_file:
        github = of_github(jobs_file, problems)
    folders = sorted(it for it in folder.iterdir() if it.is_dir()) if folder.is_dir() else []
    jobs, by_name = defaultdict(list), {}
    for it in folders:
        if commands := job(it, problems):
            jobs[called(it.name)] += commands
            by_name.update({(it.name, command.name): command for command in commands})
    commands = [it for each in jobs.values() for it in each]
    items, others = ranking(jobs), Counter()
    for command in commands:
        others.update(command.others)
    total = sum(it.known() if it.busy is None else it.busy for it in commands)
    rows = [account(name, jobs.get(name, []), github.get(name)) for name in sorted({*jobs, *github})]
    kept = {
        "version": 1,
        "seconds": round(total, 1),
        "items": [{**item, "seconds": round(item["seconds"], 1)} for item in items],
        "others": {name: round(seconds, 1) for name, seconds in others.items()},
        "commands": [len(commands), sum(it.ledger for it in commands)],
        "unexplained": round(total - sum(it.known() for it in commands), 1),
        "bazel": {kind: [round(it, 1) for it in both] for kind, both in compared(jobs).items()},
        "inside": {label: {name: round(it, 1) for name, it in parts.most_common()} for label, parts in inside(jobs).items()},
        "variants": programs(folders, problems),
        "proofs": of_proofs(folders, by_name, problems),
        "jobs": [{key: round(it, 1) if isinstance(it, float) else it for key, it in row.items()} for row in rows],
        "problems": problems,
    }
    return kept, page(kept)


def minutes(seconds):
    return f"{seconds / 60:.1f}"


def table(head, rows):
    return [f"| {' | '.join(row)} |" for row in (head, ["---"] * len(head), *rows)]


def the_costliest(kept):
    items, total, (commands, exact) = kept["items"], kept["seconds"], kept["commands"]

    def row(number, what, kind, seconds, *more):
        return [number, what, kind, minutes(seconds), f"{100 * seconds / total:.1f}%", *(more or ("", "", ""))]

    rows = []
    for number, item in enumerate(items[:MOST], 1):
        what, made, seconds = item["what"].replace("|", "/")[:120], item["made"], item["seconds"]
        each = minutes(seconds / made) if made else ""
        rows.append(row(str(number), f"`{what}`", item["kind"], seconds, str(made or "?"), each, str(len(item["jobs"]))))
    if items[MOST:]:
        rows.append(row("", f"{len(items) - MOST} others", "", sum(item["seconds"] for item in items[MOST:])))
    rows += [row("", name, "", seconds) for name, seconds in sorted(kept["others"].items(), key=lambda it: -it[1])]
    rows.append(row("", "**unexplained**", "", kept["unexplained"]))
    lines = [
        "### What cost the most",
        "",
        f"The measured commands of this run's jobs used {total / 60:.0f} processor minutes. That isn't elapsed time: a step that",
        "keeps three processors busy for a minute costs three.",
    ]
    if exact < commands:
        lines.append(
            f"Of {commands - exact} of the {commands} commands only Bazel's figures by kind of step are known. This splits them."
        )
    ended = [row for row in kept["jobs"] if row["minutes"] is not None]
    if missing := [row["job"] for row in ended if not row["measured"]]:
        lines.append(f"Nothing was measured in {len(missing)} of the {len(ended)} jobs that had ended: {', '.join(missing)}.")
    return [*lines, "", *table(["", "What", "Kind", "Processor minutes", "Share of all", "Made", "Each", "Jobs"], rows)]


def inside_tests(kept):
    lines, ranked = [], {item["what"] for item in kept["items"][:MOST]}
    for label in sorted(kept["inside"].keys() & ranked):
        parts = list(kept["inside"][label].items())
        most = [f"`{name}` {minutes(seconds)}" for name, seconds in parts[:INSIDE]]
        rest = minutes(sum(seconds for _, seconds in parts[INSIDE:]))
        lines += ["", f"Inside `{label}`, processor minutes: {', '.join(most)}, all others {rest}"]
    if kept["variants"]:
        said = [f"`{name}` {minutes(it['seconds'])}, {it['made']}, {it['kept']}" for name, it in kept["variants"].items()]
        lines += [
            "",
            "The programs of variants_test by its own log, each with the compiler's processor minutes, the checked modules that it "
            f"made, and those that lay there from an earlier step: {'; '.join(said[:INSIDE])}",
        ]
    return lines


def around_the_proofs(found, whole):
    """What proof steps used beside their declarations, which no other row shows."""
    rows, all_of, unmatched = [], Counter(), sum(sums.get("unmatched", 0) for sums in found.values())
    for kind, sums in [*sorted(found.items(), key=lambda it: -it[1].get("processor", 0)), ("**all**", all_of)]:
        if not (number := sums.get("steps", 0)):
            continue
        if sums is not all_of:
            all_of.update(sums)
        used, declared, phases, around = (sums.get(it, 0) for it in ("processor", "declarations", "phases", "around"))
        left = used - declared - phases - around
        each = [f"{it / number:.1f}" for it in (around, left)]
        rows.append([kind, f"{number:.0f}", *map(minutes, (used, declared, phases, around, left)), *each])
    if not rows:
        return []
    left = all_of["processor"] - all_of["declarations"] - all_of["phases"] - all_of["around"]
    waited = all_of["workers"] - all_of["declarations"] - left
    return [
        "",
        "What these steps used beside their declarations. Such a cost can be small in each step and still large in all of them.",
        "",
        *table(
            [
                "Step",
                "Made",
                "Processor minutes",
                "In declarations",
                "Compiler's phases outside the check",
                "Around the compiler's phases",
                "In the check, in no declaration",
                "Seconds each, around",
                "Seconds each, in the check",
            ],
            rows,
        ),
        "",
        "- This is only about x86-64, and about steps that the ledger, Bazel's profile and the step's own rows saw equally often."
        f" {unmatched:.0f} others are left out.",
        "- Processor minutes are measured. Those in declarations are a worker's, by the clock. The next two columns are by the",
        "  clock too, and count as one busy processor. Around the phases are the program's start and end and the script that",
        "  hashes the inputs and packs the result. For typing and logic it is all but their check.",
        "- What was used in the check, but in no declaration, is a difference and so an estimate. It is too low where a step",
        "  waited for a processor, and too high where it kept several busy outside the check. In all it is"
        f" {100 * left / whole:.1f}% of this run's processor time.",
        f"- By the same difference, workers of these checks waited for {minutes(waited)} minutes.",
    ]


def inside_proofs(kept):
    found = kept["proofs"]
    if not (work := found["work"]):
        return []
    whole, made = sum(seconds for *_, seconds, _ in work) or 1, Counter()
    for item in kept["items"]:
        made[item["kind"].removeprefix("Rattle").lower()] += item["made"]
    rows = [
        [str(number), f"`{family}`", phase, minutes(seconds), f"{100 * seconds / whole:.1f}%", proof_ranking.how(phase), str(steps)]
        for number, (family, phase, seconds, steps) in enumerate(work[:MOST], 1)
    ]
    if rest := work[MOST:]:
        seconds = sum(it for *_, it, _ in rest)
        rows.append(["", f"{len(rest)} others", "", minutes(seconds), f"{100 * seconds / whole:.1f}%", "", ""])
    said = [f"{number} of {max(number, made[kind])} {kind}" for kind, number in found["steps"].items()]
    lines = [
        "",
        "### What the proofs cost inside",
        "",
        f"By what AnTT and the compiler said in these steps: {', '.join(said)}. The jobs for ARM64 and macOS don't say it, nor do",
        "builds that tests start. A worker's minute is by the clock, so these are no processor minutes, and workers run side by",
        "side. Split means that a family's measured time is split by the steps that AnTT counted in each phase. A family is a kind",
        "of declaration, such as the lemmas that a crate needs.",
        "",
        *table(["", "Family", "Phase", "Worker minutes", "Share", "How it is known", "In so many steps"], rows),
        "",
    ]
    for kind, phases in found["elapsed"].items():
        parts = [f"{phase} {minutes(seconds)}" for phase, seconds in phases.items() if seconds >= 30 and phase != "waiting"]
        if parts:
            lines.append(f"- {kind}, minutes by the clock, over all its steps: {', '.join(parts)}")
    kernel, elaboration = proof_ranking.both(work)
    lines.append(
        f"- In all, elaboration {minutes(elaboration)} and the kernel, with preparing, {minutes(kernel)} worker minutes, measured"
    )
    waiting = sum(phases["waiting"] for phases in found["elapsed"].values())
    lines.append(f"- Workers of AnTT's checks that waited, or did what it doesn't count: {minutes(waiting)} minutes, a difference")
    lines += around_the_proofs(found["beside"], kept["seconds"])
    if not (tactics := found["tactics"]):
        return lines
    whole = sum(seconds for *_, seconds, _ in tactics) or 1
    rows = [
        [f"`{family}`", proof_tactics.named(tactic, result), minutes(seconds), f"{100 * seconds / whole:.1f}%", str(number)]
        for family, tactic, result, seconds, number in tactics[:MOST]
    ]
    return [
        *lines,
        "",
        "Elaborating `answers` and `proofs`, by tactic. Their measured time is split by steps. AnTT keeps the five dearest calls",
        "of each declaration of 10,000 steps or more. The last column counts those calls, or the declarations.",
        "",
        *table(["Family", "Tactic", "Worker minutes", "Share", "Number"], rows),
    ]


def each_job(kept):
    keys, sums, rows, unknown = ("room", "busy", "waiting", "idle"), Counter(), [], 0
    for row in kept["jobs"]:
        times = [f"{row[key]:.0f}" if row[key] is not None else "?" for key in ("minutes", "outside")]
        rows.append([row["job"], *times, row["longest"], *([f"{row[key]:.0f}" for key in keys] if row["room"] else ["?"] * 4)])
        sums.update({key: row[key] or 0 for key in ("minutes", "outside", *keys)})
        unknown += row["unknown"]
    total = {key: f"{sums[key]:.0f}" for key in ("minutes", "outside", *keys)}
    rows.append(["**All, side by side**", total["minutes"], total["outside"], "", *(total[key] for key in keys)])
    head = [
        "Job",
        "Minutes",
        "Outside",
        "Longest step outside, minutes",
        "Room",
        "Busy",
        "Idle while a step waited",
        "Idle otherwise",
    ]
    lines = [
        "",
        "### What each job's processors did",
        "",
        "Outside is all that the job did beside its measured commands, such as getting and handing over files. The last four",
        "columns are in processor minutes, and only about these commands. Room is what all processors could have done. A step",
        "waits if it could run but others hold the memory or processors that it asks for.",
        "",
        *table(head, rows),
    ]
    if unknown:
        lines += ["", f"Of {unknown:.0f} more processor minutes of room nothing says how many were used."]
    return lines


def page(kept):
    problems = [f"- {it}" for it in kept["problems"][:40]]
    if not kept["seconds"]:
        return ["### What cost the most", "", "No job left anything to rank.", "", *problems]
    lines = [*the_costliest(kept), *inside_tests(kept), *inside_proofs(kept), *each_job(kept)]
    if kept["bazel"]:
        most = [f"{kind} {minutes(ours)} of {minutes(bazel)}" for kind, (bazel, ours) in list(kept["bazel"].items())[:8]]
        lines += [
            "",
            f"Of the processor minutes that Bazel itself measured, the first table has: {', '.join(most)}. Bazel leaves out what a "
            "Bazel that a test starts used, so TestRunner can have more here.",
        ]
    return [*lines, "", "Not all is known:", "", *problems] if problems else lines


def main(folder, jobs_file=None):
    kept, lines = report(Path(folder), Path(jobs_file) if jobs_file else None)
    Path("costs.json").write_text(json.dumps(kept, indent=1), encoding="utf-8")
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) in (2, 3) else __doc__)
