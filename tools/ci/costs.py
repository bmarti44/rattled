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
up over all steps of the run by family of declarations and phase (proof_ranking.py).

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
from pathlib import Path

import proof_ranking
import sample_report

MOST, INSIDE = 30, 12  # rows of the ranking, and of what ran inside a test
TIMED = "variants-time-v1"
STEP = re.compile(r"(?:Checking|Running) the ([\w-]+?)(?: step)? of //([^:]*):(\S+)")
JOBS = (  # an artifact's name, and GitHub's for the job that kept it
    (r"costs-all-tests", r"all tests"),  # what the last job measured itself
    (r"part-(\w+)", r"test (\1)"),
    (r"costs-twins", r"test (1)"),  # what this machine compares after its tests
    (r"arm64-(.+)-(\w+)", r"arm64 (\1, \2 loads)"),
    (r"costs-antt-([a-z]+)-(\w+)", r"antt / \1 (\2)"),
    (r"costs-antt-([a-z]+)", r"antt / \1"),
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


def counter(found, name, end):
    """What a counter of Bazel's said, one second after another: from, to, and the processor seconds."""
    said = sorted(
        (it["ts"] / 1e6, float(next(iter(it["args"].values())))) for it in found if it.get("ph") == "C" and it["name"] == name
    )
    said.append((end, 0))
    # After a gap nobody knows what the machine did.
    return [(at, min(after, at + 5), value * (min(after, at + 5) - at)) for (at, value), (after, _) in zip(said, said[1:])]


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
        self.disk = self.stolen = self.unused = None
        self.intervals = []
        self.items, self.others, self.kinds, self.inside = [], Counter(), {}, {}
        self.series, self.waited, self.ledger, self.profile, self.faults = [], [], False, False, (0, "")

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
    it.disk, it.stolen, it.unused = kept.get("waited_for_disk"), kept.get("taken_by_the_host"), kept.get("idle")
    it.intervals = kept.get("intervals", [])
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
            action = f"{step[2]}/{step[3]}.{step[1]}"
        older = action.removesuffix(".logic")  # the name of a logic's folder in older runs
        action = older if older in sampled else action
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
        if not file.name.startswith("costs-samples"):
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


def of_github(file, problems, created, collecting):
    """Each job's start, end and steps, in seconds, by the job's name."""

    def at(it):
        return [datetime.fromisoformat(it[key].replace("Z", "+00:00")).timestamp() for key in ("started_at", "completed_at")]

    try:
        listed = [json.loads(line) for line in file.read_text().splitlines()]
        done = [it for it in listed if it["conclusion"] not in (None, "skipped")]
        if not done:
            raise ValueError("it names no job that has ended")
        found = {}
        for it in done:
            name = it["name"]
            found[name] = (*at(it), [(step["name"], *at(step)) for step in it["steps"] if step["completed_at"]])
            if it.get("created_at"):
                created[name] = datetime.fromisoformat(it["created_at"].replace("Z", "+00:00")).timestamp()
        # This job is writing its own page. Its finished steps can already identify samples, but it has no final duration.
        for it in listed:
            if it["name"] == "all tests" and it["conclusion"] is None and it.get("started_at"):
                steps = [(step["name"], *at(step)) for step in it["steps"] if step["completed_at"]]
                if steps:
                    collecting[it["name"]] = (steps[0][1], steps[-1][2], steps)
        return found
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        problems.append(f"What GitHub says about the jobs is no use: {str(error)[:100]}")
        return {}


def needs(job, jobs):
    """Dependencies of the full run in tests.yml and antt.yml, restricted to jobs that ran."""
    if job == "all tests":
        return jobs.keys() - {job}
    if job == "same-compiler":
        return jobs.keys() & {"compiler"}
    if job.startswith(("test (", "arm64 (")) or job == "macos-std":
        return jobs.keys() & {"compiler", "compile-antt"}
    if job.startswith("antt / tests ("):
        return {name for name in jobs if name.startswith(("antt / checks (", "antt / programs"))}
    if job.startswith(("antt / checks (", "antt / programs")):
        return jobs.keys() & {"antt / needed"}
    return set()


def schedule(jobs, created):
    """Longest dependency path by job duration. Waiting for a runner doesn't make a job itself any longer."""
    if not jobs:
        return {}
    paths, delays = {}, {}
    first = min(start for start, _, _ in jobs.values())

    def path(name):
        if name not in paths:
            start, end, _ = jobs[name]
            parents = needs(name, jobs)
            ready = max((jobs[p][1] for p in parents), default=first)
            gap = max(0, start - ready)
            delays[name] = {"dependencies": ready - first, "gap": gap}
            if name in created:
                delays[name]["queued"] = max(0, start - max(ready, created[name]))
            seconds, names = max(map(path, parents), default=(0, []))
            paths[name] = seconds + end - start, [*names, name]
        return paths[name]

    seconds, names = max(map(path, jobs))
    return {"seconds": seconds, "chain": names, "waits": delays}


def repeated(jobs):
    """Equal output names are leads for investigation. Only an actual cache key can decide reuse."""
    made = defaultdict(Counter)
    for job, commands in jobs.items():
        target = job[7:-1] if job.startswith("arm64 (") else "macos-std" if job == "macos-std" else "x86"
        for command in commands:
            for name, kind, count, seconds in command.items:
                # A label like "rustc" can cover many unrelated crates and has no output name.
                if count and kind.startswith("Rattle") and "/" in name:
                    made[target, kind, name].update(count=count, seconds=seconds)
    rows = [
        {"target": target, "kind": kind, "what": name, "made": it["count"], "extra": it["seconds"] * (1 - 1 / it["count"])}
        for (target, kind, name), it in made.items()
        if it["count"] > 1
    ]
    return sorted(rows, key=lambda it: -it["extra"])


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


def of_proofs(folders, problems):
    """What the proof steps of all jobs said of their time, added up."""

    def steps():
        for file in (it for folder in folders for it in sorted(folder.glob("times-*.log.gz"))):
            name, wrong = f"{file.parent.name}/{file.name}", []
            try:
                text, whole = unpacked(file)
            except (OSError, zlib.error) as error:
                problems.append(f"{name} is no use: {str(error)[:100]}")
                continue
            yield from proof_ranking.steps(text.splitlines(), wrong)
            problems.extend([f"{name} is cut off"] * (not whole))
            problems.extend(f"{name}: {it}" + f", {times} times" * (times > 1) for it, times in Counter(wrong).items())

    return proof_ranking.total(steps())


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
    problems, github, created, collecting = [], {}, {}, {}
    if jobs_file:
        github = of_github(jobs_file, problems, created, collecting)
    folders = sorted(it for it in folder.iterdir() if it.is_dir()) if folder.is_dir() else []
    jobs = defaultdict(list)
    for it in folders:
        if commands := job(it, problems):
            jobs[called(it.name)] += commands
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
        "schedule": schedule(github, created),
        "samples": sample_report.collect(folders, jobs, github | collecting, problems, called),
        "repeated": repeated(jobs),
        "unused": {
            key: sum(getattr(it, key) or 0 for it in commands)
            for key in ("disk", "stolen", "unused")
            if any(getattr(it, key) is not None for it in commands)
        },
        "unexplained": round(total - sum(it.known() for it in commands), 1),
        "bazel": {kind: [round(it, 1) for it in both] for kind, both in compared(jobs).items()},
        "inside": {label: {name: round(it, 1) for name, it in parts.most_common()} for label, parts in inside(jobs).items()},
        "variants": programs(folders, problems),
        "proofs": of_proofs(folders, problems),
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
        which = "No command ledger or Bazel profile" if kept["samples"]["jobs"] else "Nothing was measured"
        lines.append(f"{which} in {len(missing)} of the {len(ended)} jobs that had ended: {', '.join(missing)}.")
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


def inside_proofs(kept):
    found = kept["proofs"]
    if not (work := found["work"]):
        return []
    whole, made = sum(seconds for *_, seconds, _ in work), Counter()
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
    return [
        *lines,
        f"- Workers of AnTT's checks that waited, or did what it doesn't count: {minutes(waiting)} minutes, a difference",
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


def overview(kept):
    lines = []
    if plan := kept["schedule"]:
        chain = " → ".join(plan["chain"])
        waits = plan["waits"]
        gap = max(waits, key=lambda name: waits[name]["gap"])
        through = "completed jobs" if "all tests" not in waits else "all jobs"
        lines += [
            "### Longest chain",
            "",
            f"{chain} took {plan['seconds'] / 60:.2f} minutes across {through}, excluding gaps between jobs.",
            f"The longest gap after dependencies ended was {minutes(waits[gap]['gap'])} minutes before {gap}.",
        ]
        if "queued" in waits[gap]:
            lines.append(f"Up to {minutes(waits[gap]['queued'])} minutes of that could be waiting for a machine after creation.")
        lines.append("")
    if used := kept["unused"]:
        amounts = {"unused": "idle", "disk": "waiting for disk", "stolen": "taken by the host"}
        parts = [f"{minutes(used[key])} {label}" for key, label in amounts.items() if key in used]
        lines += [f"Linux counted processor minutes during the measured commands. The breakdown was {', '.join(parts)}.", ""]
    if rows := kept["repeated"]:
        total = sum(row["extra"] for row in rows)
        lines += [
            "### Made more than once",
            "",
            f"Named Rattle outputs account for an estimated {minutes(total)} processor minutes of repeats at mean cost.",
            "The count separates targets and load modes. It can still include different inputs and deliberate comparisons.",
            "",
            *table(
                ["Output", "Target", "Action", "Made", "Extra processor minutes"],
                [
                    [
                        f"`{row['what'].replace('|', '/')[:100]}`",
                        row["target"],
                        row["kind"],
                        str(row["made"]),
                        minutes(row["extra"]),
                    ]
                    for row in rows[:10]
                ],
            ),
            "",
        ]
    return lines


def page(kept):
    problems = [f"- {it}" for it in kept["problems"][:40]]
    intro = [*overview(kept), *sample_report.page(kept["samples"])]
    if not kept["seconds"]:
        return [*intro, "### What cost the most", "", "No job left anything to rank.", "", *problems]
    lines = [*intro, *the_costliest(kept), *inside_tests(kept), *inside_proofs(kept), *each_job(kept)]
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
    with Path("costs.json").open("w", encoding="utf-8") as file:
        json.dump(kept, file, indent=1)
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) in (2, 3) else __doc__)
