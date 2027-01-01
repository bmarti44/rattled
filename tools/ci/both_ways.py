# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A run whose proof steps ask AnTT both ways: with the project as the compiler made it, as every step does, and by the bytes of
its question. A step compares the two answers and all files that AnTT leaves, and fails if they differ.

    both_ways.py start                   before anything else: whether this full run may ask both ways
    both_ways.py compare FOLDER FOUND    in the last job: each job has a whole report, and what it left to others was compared

A step's outputs are those of the usual way, so a run that compared nothing would look as green as any other. Each check leaves a
mark (rattle/compiler/antt-facade/src/check/question/marks.rs), and Bazel leaves a folder for each step. So each job counts both,
and is red if a step has no mark, or one that says that it wasn't compared. Only these may ask as usual alone, or not at all:

- `taken`: this job took the step from another of the run.
- `once`: the step's target is in shares.json, and another part is the first to make it. Two parts or more make each such step
  from scratch anyway, and the last job compares their files. So those of a process that asked both ways have to be those of one
  that knew only the usual way. A logic that all parts check is compared in the first part alone.
- `axiom`: the target may use an axiom. What AnTT infers in an axiom's statement can differ from one check to the next.
- `nothing`: there is nothing to prove, and the output is empty. Only the theorem of a crate's tests can be so, and the theorem
  and the verdict of the program that runs those with `io` clauses.

A question's name stands for all that an answer can hang on, and a kept answer would go by it from one job to another. So if two
steps of a run ask the same, in whichever jobs, both have to keep the same of AnTT's answer. If not, that is a difference like one
between the two ways. Only a job that asked both times still has both outputs, and it keeps them. What a job handed to others is
in an archive, which such a run keeps as long.

The turn, 0 or 1, says which half of the questions goes by its bytes first. Both ways share a process, so after a run on each turn
each question has gone each way in a process that had nothing of the other yet.

If the two ways ever differ, the run stays red, also after a job that was started again: each attempt keeps its report, and no
attempt may have found such a fault. Only a new commit can mend it. The last words of the job name the step and what differs. Both
outputs are in the artifact differs-PART-ATTEMPT, of the first few such steps of a job.

Bazel throws away what a failed step wrote, so all this comes from the marks alone. A check that began and didn't end may have been
about to differ. So that stays too, and so does a mark that nobody can read, but a new run of the same commit can do better. The
same holds for a job that asked and left no report, as its machine was lost. The last job asks GitHub which attempts there were.

A run never asks for this on main or a tag, and verdict.sh, a release and the recheck don't know the option. A full run asks only on
a branch trial/..., which never merges. If its commit got into main, ../dev/merge.py would take it for a red run of all tests.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import earlier
import receipts

ASKED = "--define=both_ways="
MARKS = "build/questions"
DIFFERS = "differs"  # the folder below that with both outputs, and the start of the artifact's name
BOTH, AXIOM = "both", "it may rest on an axiom"
UNFINISHED = "a check of it began and didn't end"
# The steps of the workflow that ask, and the names of their jobs as GitHub lists them.
ASKING = ("Prove this part's share of what several parts need", "Test", "Prove this job's half", "Prove")
JOB = re.compile(r"test \((\d+)\)|(macos-std)|arm64 \((\S+), (\w+) loads\)")
KINDS = ("contracts", "typing", "linked-theorem", "theorem", "verdict", "logic")
# rattle_test and the macro for a crate (../../rattle/bazel/rules.bzl) give these steps their names. The compiler looks for such
# tests first and leaves an empty file if there are none. Any other step that leaves one has asked AnTT, or has gone wrong.
NOTHING = re.compile(r".+(\.tests\.theorem|_io_harness\.(theorem|verdict))")
# The first part of a run proves a whole compiler, which needs them all.
LOGICS = ("//bazel:checked_linux_logic", "//bazel:checked_logic", *(f"//compiler:{it}logic" for it in ("", "backend_", "front_")))
MARK = re.compile(r"(new|none|[0-9a-f]{64})\.[0-9a-f]{8}(\.ended)?")
PLACE = re.compile(r"bazel-out/[^/]+/bin/(.+?)(\.cache)?")
# What a mark says in numbers. Of the memory it has what the process held at that time, and the most that it had held by then.
ONE = re.compile(r"(question-us|bytes|today-us|project-us|by-bytes-us) (\d+)")
HELD = re.compile(r"((?:before|question|today|project|by-bytes)-kb) (\d+) (\d+)")
READ = re.compile(r"(today-read|by-bytes-read|looked-at) (\d+) bytes of interfaces, read in (\d+) us, xxh64 in (\d+) us")
LISTED = re.compile(r"compared (\d+) bytes of a checked folder in (\d+) us")
# And in sums: of each field of the question, of what AnTT opened of the logic, and of each part that the step keeps of the answer.
SUMS = r"(?: \w+=[0-9a-f]{16})+"
TOLD = {
    "sums": re.compile(SUMS),
    "opened": re.compile(r" \d+ files of checked folders, [0-9a-f]{64}"),
    "answer": re.compile(rf" no|{SUMS}"),
}
LASTING = ("differed", "unfinished")  # the faults in a job's report that no later attempt mends
MOST = 20  # faults that a report names
KEPT = 3  # questions with two answers of which a job keeps both outputs
FEW = 100  # If fewer questions were asked in several jobs, their answers say little about those of all others.


def turn(options=()):
    """`0` or `1` if this run asks both ways, or nothing."""
    given = [word.removeprefix(ASKED) for word in options if word.startswith(ASKED)]
    asked = given[-1] if given else os.environ.get("BOTH_WAYS", "")
    if asked in ("", "off"):
        return ""
    if asked not in ("0", "1"):
        raise SystemExit(f"error: a run asks both ways on turn 0 or 1, not {asked}")
    if os.environ.get("GITHUB_REF_TYPE") == "tag" or os.environ.get("GITHUB_REF_NAME") == "main":
        raise SystemExit("error: the proofs of main and of a tag are asked for as usual alone")
    return asked


def start():
    """A full run that leaves out most tests says nothing of main. So its commit had better not get there."""
    if turn() and not os.environ.get("GITHUB_REF_NAME", "").startswith("trial/"):
        raise SystemExit("error: a full run asks AnTT both ways only from a commit of its own on a branch trial/...")


def options(rattle, asked, once=()):
    """For Bazel. Each command of a job needs the same, or Bazel makes its steps again."""
    folder = (rattle / MARKS).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    words = [f"{ASKED}{asked}", f"--define=questions={folder}", f"--sandbox_writable_path={folder}"]
    return [*words, f"--define=asked_once={','.join(once)}"] if once else words


def asked_once(part, parts):
    """The targets that this part asks for as usual alone, since another part compares them. Only for a run whose parts share."""
    import shares

    first = dict.fromkeys(LOGICS, 1)
    for maker, labels in sorted(shares.plan(shares.table(), int(parts)).items()):
        for label in labels:
            first.setdefault(label, maker)
    return sorted(label for label, maker in first.items() if maker != int(part))


def steps(rattle):
    """Where the checks of each step write, its path below bazel-bin, and its first output. The rule declares that folder, so it is
    there after every step that ended, whether or not that asked anything."""
    root = rattle / "bazel-out"
    for top in sorted(root.glob("*/bin")):
        for name, below, _ in os.walk(top):
            folder = Path(name)
            # A checked logic's own output is the folder.
            is_logic = receipts.LOGIC.fullmatch(folder.name)
            made = [folder / it for it in below if it.endswith(".cache")]
            below[:] = [] if is_logic else sorted(it for it in below if not it.endswith((".cache", ".runfiles", "record")))
            for place in [folder] if is_logic else sorted(made):
                output = place.with_name(place.name.removesuffix(".cache"))
                yield str("bazel-out" / place.relative_to(root)), str(output.relative_to(top)), output


def label_of(step):
    """The target that a step is of."""
    package, _, name = step.rpartition("/")
    kind = next((f".{kind}" for kind in KINDS if name.endswith(f".{kind}")), "")
    return f"//{package}:{name.removesuffix(kind)}"


def key_of(output):
    """The step's key in checked.sh, if it went through that, and whether another job made it."""
    found = [it for it in output.with_name(f"{output.name}.record").glob("*") if it.suffix in (".tar", ".taken")]
    if len(found) > 1:
        raise ValueError(f"{output} has {len(found)} records")
    return (found[0].stem, found[0].suffix == ".taken") if found else ("", False)


class Check(NamedTuple):
    """What its mark says of one."""

    place: str  # the folder in which it wrote, or nothing if it ended before it said that
    how: str  # BOTH, UNFINISHED, or why it wasn't compared
    numbers: Counter
    fault: str  # how its two ways differ
    asked: list  # the name of its question, and then what it says for each of TOLD, or nothing

    def step(self):
        return PLACE.fullmatch(self.place)[1] if self.place else "an unknown step"


def read(file):
    """A mark. If its check didn't end, it can have none, some or all of its lines, and the last of them can be cut."""
    if not (match := MARK.fullmatch(file.name)):
        raise ValueError("unknown mark")
    *lines, cut = file.read_text(encoding="utf-8", errors="replace").split("\n")
    if match[2] and cut:
        raise ValueError(f"no end of the line {cut!r}")
    place, how, *lines = [*lines, *[cut] * cut.startswith("fault "), "", ""]  # of a fault, its first word says enough
    if not PLACE.fullmatch(place) and (match[2] or place):
        raise ValueError(f"no step writes in {place!r}")
    numbers, why, fault, says = Counter({"checks": 1, how: 1}), [], "", {}
    for line in filter(None, lines):
        word, _, rest = line.partition(" ")
        if one := ONE.fullmatch(line):
            numbers.update({one[1]: int(one[2])})
        elif held := HELD.fullmatch(line):
            numbers.update({held[1]: int(held[2]), f"most-{held[1]}": int(held[3])})
        elif spent := READ.fullmatch(line):
            numbers.update({f"{spent[1]}-{what}": int(spent[at]) for at, what in enumerate(("bytes", "us", "xxh64-us"), 2)})
        elif listed := LISTED.fullmatch(line):
            numbers.update({"listed-bytes": int(listed[1]), "listed-us": int(listed[2])})
        elif word in TOLD and TOLD[word].fullmatch(f" {rest}"):
            says[word] = rest
        elif word in ("why", "uncompared"):
            why.append(rest)
        elif word == "fault":
            fault = rest
        elif word == "unnamed":
            numbers.update([line])
        elif word not in ("left", "unkept"):
            raise ValueError(f"unknown line {line!r}")
    kept = f"{DIFFERS}/{file.name.removesuffix('.ended')}"
    if (file.parent / kept).is_dir():  # which is there before the line on the fault
        fault = f"{fault or 'its two ways differ, and it ended before it said in what'}, with both outputs in {kept}"
    if not match[2]:
        why = [UNFINISHED]
    elif how not in ("both, by the bytes first", "both, by the bytes last") and (how != "today" or not why):
        raise ValueError(f"it doesn't say how the check was answered, but {how!r}")
    elif not (why or fault or {"sums", "answer"} <= says.keys()):
        raise ValueError("it doesn't say what was asked, or what the step keeps of the answer")
    return Check(place, "; ".join(why) or BOTH, numbers, fault, [match[1], *(says.get(word, "") for word in TOLD)])


def told(rattle):
    """What the marks of this job say, whatever became of the steps: each check, what each step asked and got, what differed, and
    what nobody knows the end of."""
    checks, questions, places, differed, unfinished = [], {}, {}, [], []
    try:
        files = sorted(it for it in (rattle / MARKS).iterdir() if it.name != DIFFERS)
    except OSError as why:
        return [], {}, [], [f"nobody can read the marks of this job. {why!r}"]
    for file in files:
        try:
            it = read(file)
        except (OSError, ValueError) as why:
            unfinished.append(f"nobody can read the mark {file.name}: {why}")
            continue
        checks.append(it)
        if it.fault:
            differed.append(f"{it.step()}: {it.fault}")
        elif it.how == UNFINISHED:
            unfinished.append(f"{it.step()}: {UNFINISHED}")
        if it.asked[-1]:
            questions.setdefault(it.step(), []).append(it.asked)
            places.setdefault(it.step(), rattle / it.place)
    for name, answers in unequal({"this job": questions}):
        differed.append(in_words(name, answers) + keep(rattle, name, [places[step] for step, _ in answers.values()]))
    return checks, questions, differed, unfinished


def add(total, its):
    """For steps with several checks. A process says at each time what it has held at most so far."""
    for name, n in its.items():
        total[name] = max(total[name], n) if name.endswith("-kb") else total[name] + n


def with_axioms():
    """The targets that may use one. A target has to name all that those below it use."""
    import tests

    return set(tests.query(r'attr("axioms", "[^\[\]]", //...)'))


def looked_at(rattle, checks, once, axioms):
    """How each step of this job went, with its keys, the numbers of each, and what wasn't compared."""
    said, counted, found, numbers, errors = {}, {}, {}, {}, []
    for it in checks:
        if not it.fault:  # which ended the step
            said.setdefault(it.place, set()).add(it.how)
            add(counted.setdefault(it.place, Counter()), it.numbers)
    for place, step, output in steps(rattle):
        label, (key, was_taken), asked = label_of(step), key_of(output), said.pop(place, set())
        if asked == {BOTH}:
            how = BOTH
        elif asked == {AXIOM} and label in axioms:
            how = "axiom"
        elif asked:
            how = "wrong"
            if others := asked - {BOTH, UNFINISHED}:
                errors.append(f"{step} wasn't compared. {'; '.join(sorted(others))}")
        elif was_taken:
            how = "taken"
        elif label in once:
            how = "once"
        elif NOTHING.fullmatch(step) and output.is_file() and not output.stat().st_size:
            how = "nothing"
        else:
            how = "wrong"
            errors.append(f"{step} ran, and no check of it left a mark")
        found.setdefault(how, {}).setdefault(step, []).append(key)
        add(numbers.setdefault(step, Counter()), counted.get(place, {}))
    gone = {place: others for place, asked in said.items() if (others := asked - {UNFINISHED})}
    errors += [f"a check in {place} belongs to no step that ended: {'; '.join(sorted(others))}" for place, others in gone.items()]
    if not once and not found.get(BOTH):
        errors.append("no step went both ways")
    return found, numbers, errors


def answered(jobs):
    """For each question that has a name, all its answers, and each step that got it with its job."""
    found = {}
    for job, questions in jobs.items():
        for step, its in questions.items():
            for name, _, _, answer in its:
                if name != "none":
                    found.setdefault(name, {}).setdefault(answer, []).append((step, job))
    return found


def unequal(jobs):
    """Each question with several answers, and the first step that got each."""
    for name, answers in sorted(answered(jobs).items()):
        if len(answers) > 1:
            yield name, {answer: steps[0] for answer, steps in answers.items()}


def in_words(name, answers):
    parts = [dict(part.split("=") for part in answer.split() if part != "no") for answer in answers]
    others = [part for part in parts[0] if len({its.get(part) for its in parts}) > 1]
    what = "one of them no" if "no" in answers else f"with other {' and '.join(others)}"
    where = ", and ".join(f"{step} in {job}" for step, job in answers.values())
    return f"the question {name} got {len(answers)} answers, {what}: {where}"


def keep(rattle, name, places):
    """Copies what steps of this job made, for the first few such questions. Returns words that say where, below the marks."""
    folder = rattle / MARKS / DIFFERS
    # Of a checked logic, both are the folder. Of a step that failed, neither is there.
    outputs = [{it for it in (place, place.with_name(place.name.removesuffix(".cache"))) if it.exists()} for place in places]
    if len(list(folder.glob("*-answers"))) >= KEPT or not any(outputs):
        return ""
    try:
        for number, files in enumerate(outputs, 1):
            to = folder / f"{name}-answers" / str(number)
            to.mkdir(parents=True)
            for file in files:
                (shutil.copytree if file.is_dir() else shutil.copy2)(file, to / file.name)
    except OSError as why:
        return f", and its outputs can't be kept: {why!r}"
    return f", with {'both outputs' if all(outputs) else 'what is left of them'} in {DIFFERS}/{name}-answers"


def report(rattle, part, asked, once=()):
    """Writes both-PART.json. Returns what there is to say of it, and then the worst fault, if there is any."""
    file = Path(f"both-{part}.json")
    file.unlink(missing_ok=True)
    checks, questions, *lasting = told(rattle)  # first, since no fault below may hide what it finds
    try:
        found, numbers, errors = looked_at(rattle, checks, set(once), with_axioms())
    except (OSError, ValueError, subprocess.CalledProcessError) as why:
        found, numbers, errors = {}, {}, [f"nothing says which steps went both ways. {why!r}"]
    numbers = {step: its for step, its in numbers.items() if its}
    data = {"turn": asked, "errors": errors, "steps": found, "numbers": numbers, "questions": questions}
    file.write_text(json.dumps(data | dict(zip(LASTING, lasting)), sort_keys=True), encoding="utf-8")
    return said_of([data]) + faults(*lasting, errors), last_words(*lasting, errors)


def last_words(differed, unfinished, errors):
    """An error for the end of a job's log. A difference stands on the run's page too, since it's what such a run looks for."""
    if differed:
        print(f"::error title=AnTT gave one question two answers::{differed[0]}")
    first, *more = [*differed, *unfinished, *errors, ""]
    return f"error: {first}{f', and {len(more) - 1} more' if more[1:] else ''}" if first else ""


def faults(differed, unfinished, errors):
    lines = []
    for word, all_of_them in (("DIFFERENT", differed), ("NOT FINISHED", unfinished), ("NOT COMPARED", errors)):
        lines += [f"- {word}: {it}" for it in all_of_them[:MOST]]
        if len(all_of_them) > MOST:
            lines.append(f"- {word}: {len(all_of_them) - MOST} more")
    return lines


def said_of(reports):
    """How many steps went which way, and what that cost."""
    ways, total, most = Counter(), Counter(), []
    for data in reports:
        ways.update({how: sum(map(len, its.values())) for how, its in data["steps"].items()})
        for step, its in data["numbers"].items():
            total.update({name: n for name, n in its.items() if not name.endswith("-kb")})
            # The first way to end says what one needs, and the other what both do.
            if ends := sorted(its[name] / 2**20 for name in ("most-today-kb", "most-by-bytes-kb") if name in its):
                most.append((ends[-1], ends[0], step))
    seconds = Counter({name: n / 1e6 for name, n in total.items() if name.endswith("-us")})
    size = Counter({name: n / 1e9 for name, n in total.items() if name.endswith("bytes")})
    first, last = total["both, by the bytes first"], total["both, by the bytes last"]
    others = ", ".join(f"{ways[how]} {how}" for how in ("axiom", "once", "taken", "nothing", "wrong"))
    lines = [
        f"{ways[BOTH]} steps asked AnTT both ways, {first} of their {first + last} checks by the bytes first. Others: {others}",
        f"AnTT took {seconds['today-us']:.0f} s as usual and {seconds['by-bytes-us']:.0f} s by the bytes. The questions had "
        f"{size['bytes']:.1f} GB, and took {seconds['question-us']:.0f} s to write and {seconds['project-us']:.0f} s to read",
        f"Interfaces: whoever looks for damage read {size['looked-at-bytes']:.1f} GB in {seconds['looked-at-us']:.0f} s, and "
        f"{seconds['looked-at-xxh64-us']:.0f} s for their xxh64. AnTT as usual read {size['today-read-bytes']:.1f} GB in "
        f"{seconds['today-read-us']:.0f} s, and {seconds['today-read-xxh64-us']:.0f} s for theirs",
        f"Checked folders: {size['listed-bytes']:.1f} GB, {seconds['listed-us']:.0f} s to read them and for their SHA-256",
    ]
    unnamed = {name.partition(" ")[2]: n for name, n in sorted(total.items()) if name.startswith("unnamed ")}
    lines += [f"{n} questions couldn't have a kept answer. They don't name {why}" for why, n in unnamed.items()]
    lines += [f"{both:.1f} GiB after both ways, {one:.1f} after one: {step}" for both, one, step in sorted(most, reverse=True)[:5]]
    return lines


def said_of_answers(jobs, groups):
    """How many questions were asked in several jobs, each with a machine of its own. If they are few, that shows little."""
    found = answered(jobs)
    several = {name: answers for name, answers in found.items() if len({job for its in answers.values() for _, job in its}) > 1}
    same = sum(len(answers) == 1 for answers in several.values())
    first = [next(iter(answers.values()))[0][0] for answers in several.values()]
    kinds = Counter(next((kind for kind in KINDS if step.endswith(f".{kind}")), "logic") for step in first)
    count, others = asked_otherwise(jobs, groups)
    few = "These are so few that they say little about whether a question gets the same answer everywhere"
    return [
        f"{len(several)} of {len(found)} questions were asked in more than one job, and {same} of them got the same answer in each",
        *(f"{n} of these were asked by a step of the kind {kind}" for kind, n in sorted(kinds.items())),
        *[few] * (len(several) < FEW),
        f"{count} steps were asked both ways in more than one job of a target, and {len(others)} of them had another question",
        *(f"- ANOTHER QUESTION: {it}" for it in others[:MOST]),
    ]


def asked_otherwise(jobs, groups):
    """How many steps several jobs of a group asked, and those of them whose question was another. It's the same step if it has the
    same path. Nothing is wrong with these, but an answer that one job keeps would be of no use to the other."""
    count, others = 0, []
    for group in groups:
        its = {job: questions for job, questions in jobs.items() if job.partition(",")[0] in group}
        for step in sorted({step for questions in its.values() for step in questions}):
            (first, one), *rest = [(job, questions[step]) for job, questions in its.items() if step in questions]
            count += bool(rest)
            for job, other in rest:
                if [name for name, *_ in one] != [name for name, *_ in other]:
                    others.append(f"{step} in {first} and {job}, with other {' and '.join(fields(one, other))}")
                    break
    return count, others


def fields(one, other):
    """Those in which two steps' questions differ."""
    if len(one) != len(other):
        return ["number of checks"]
    sums = [[dict(it.split("=") for it in question[1].split()) for question in step] for step in (one, other)]
    return sorted({name for a, b in zip(*sums) for name in a if a[name] != b.get(name)}) or ["bytes"]


def uncompared(reports):
    """What these jobs left to each other, and none of them compared. A step without a key is known by its path alone."""
    compared = {}
    for data in reports:
        for how in (BOTH, "axiom"):
            for step, keys in data["steps"].get(how, {}).items():
                compared.setdefault(step, set()).update(keys)
    for data in reports:
        for how in ("taken", "once"):
            for step, keys in data["steps"].get(how, {}).items():
                for key in keys:
                    if step not in compared or (key and compared[step].isdisjoint({key, ""})):
                        yield f"{step} was left to another job, and none compared it with the key {key or 'none'}"


def asked_in():
    """Each job of this run that began to ask AnTT, with the number of that attempt. If a job isn't started again, GitHub lists it
    for the later attempts too, with the same times. If its machine was lost, the step that asked has a time and no conclusion."""
    attempts = {}
    for job in earlier.listing(f"runs/{int(os.environ['GITHUB_RUN_ID'])}/jobs?filter=all&per_page=100", "jobs"):
        if any(it["name"] in ASKING and it["started_at"] and it["conclusion"] != "skipped" for it in job["steps"]):
            match = JOB.fullmatch(job["name"])
            name = "-".join(filter(None, match.groups())) if match else job["name"]
            attempts.setdefault((name, job["started_at"]), []).append(job["run_attempt"])
    return {(name, min(its)) for (name, _), its in attempts.items()}


def compare(folder, found):
    """Nobody else would notice a job that left no report."""
    import arm64_shares

    attempts = {}
    for file in Path(folder).glob("both-*/both-*.json"):
        name, _, attempt = file.parent.name.removeprefix("both-").rpartition("-")
        attempts.setdefault(name, {})[int(attempt)] = json.loads(file.read_text(encoding="utf-8"))
    reports = {name: its[max(its)] for name, its in sorted(attempts.items())}
    differed, unfinished = (
        [
            f"{it} ({where}{name}-{attempt})"
            for name, its in sorted(attempts.items())
            for attempt, data in sorted(its.items())
            for it in data[kind]
        ]
        for kind, where in zip(LASTING, (f"in the artifact {DIFFERS}-", "in the report both-"))
    )
    # Each attempt had a machine of its own.
    asked = {
        name + (f", attempt {attempt}" if attempt > 1 else ""): data["questions"]
        for name, its in sorted(attempts.items())
        for attempt, data in sorted(its.items())
    }
    found_by_one = " ".join(differed)
    differed += [in_words(name, answers) for name, answers in unequal(asked) if name not in found_by_one]
    [results] = Path(found).glob("results-1-of-*.json")
    parts = [str(part) for part in range(1, int(results.stem.rpartition("-")[2]) + 1)]
    # The same path is another step in another group, since that is for another target.
    groups = [parts, ["macos-std"], *([name, other] for name, other in arm64_shares.JOBS.items() if name < other)]
    names = {name for group in groups for name in group}
    errors = [f"no report of {name}" for name in sorted(names - reports.keys())]
    errors += [f"an unknown report of {name}" for name in sorted(reports.keys() - names)]
    errors += [f"{name}: {error}" for name, data in reports.items() for error in data["errors"]]
    if len({data["turn"] for data in reports.values()}) > 1:
        errors.append("the jobs had different turns")
    try:
        began, there = asked_in(), {(name, attempt) for name, its in attempts.items() for attempt in its}
        unfinished += [f"{name} asked AnTT in attempt {attempt} and left no report" for name, attempt in sorted(began - there)]
        errors += [f"GitHub doesn't list that {name} asked AnTT in attempt {attempt}" for name, attempt in sorted(there - began)]
    except Exception as why:  # whatever it is, what differed has to be told
        errors.append(f"GitHub doesn't say which attempts asked AnTT. {why!r}")
    for group in groups:
        errors += uncompared([reports[name] for name in group if name in reports])
    lines = said_of(reports.values()) + said_of_answers(asked, groups)
    earlier.tell("\n".join(lines + faults(differed, unfinished, errors)))
    if words := last_words(differed, unfinished, errors):
        raise SystemExit(words)


if __name__ == "__main__":
    {"start": start, "compare": compare}[sys.argv[1]](*sys.argv[2:])
