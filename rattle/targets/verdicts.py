#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Builds each proved program of this repository with its verdict for the target of build/rattle, and compares what can't
have one with the target's list.

    targets/verdicts.py [ANSWERS [PART/PARTS]]
    targets/verdicts.py --all TARGET ANSWERS...

Bazel says which programs there are, so a new one is asked about too. All have to get a verdict but those in
targets/TARGET/tests/no_verdict.txt, which gives the reason for each. It is an error if one of them gets a verdict now, or
if the compiler gives another reason, or if fewer programs than the list says have a verdict. ANSWERS, a file, gets a line
for each program, also when something fails. After the label and a tab comes the word verdict or the reason as a JSON string.

With PART/PARTS it asks only about the programs of that part, so that several machines can share the work. Then `--all`
reads the answers of all parts, judges them again, and fails if a program has none or two, or if there are too few verdicts.

It runs on Linux and starts no program. build/rattle has to be a compiler for the target without proofs, as
targets/aarch64-linux/tests/whole.sh makes it. Only `verdict.sh` gives a verdict that counts: it takes a proved compiler and
checks the proofs again.
"""

import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RATTLE.parent / "tools/ci"))
from tests import part_of  # noqa: E402

COMPILER = RATTLE / "build/rattle"
# Not the same program again at a fixed level, nor what a library's own verdict is built from.
PROVED = """
let programs = attr(proved, 1, kind("^_(hosted_|conditional_)?binary rule$", //...)) in
$programs except filter("[.](baseline|o3|o3_crates)$", $programs) except attr(whole_crates, 1, $programs)
"""
NEVER = "never asked: "


def fail(message):
    sys.exit(f"error: {message}")


def run(*command, **options):
    return subprocess.run(command, cwd=RATTLE, text=True, stdin=subprocess.DEVNULL, **options)


def bazel(verb, *words, **options):
    return run("bazelisk", verb, "--noshow_progress", *words, **options)


def said(*command):
    return run(*command, stdout=subprocess.PIPE, check=True).stdout


def exceptions(text):
    """The reason for each label below a line with `==`, the reasons that hold for any program, and how many verdicts there
    are at least."""
    reasons, anywhere, least, reason, used = {}, [], 0, None, True
    for line in text.splitlines():
        if line.startswith("== any: "):
            anywhere.append(line.removeprefix("== any: "))
            reason = None
        elif line.startswith("== at least: "):
            least, reason = int(line.removeprefix("== at least: ")), None
        elif line.startswith("== "):
            if not used:
                fail(f"no program stands below the reason {reason!r}")
            reason, used = line.removeprefix("== "), False
        elif line.startswith("//"):
            if reason is None or line in reasons:
                fail(f"{line} has no reason of its own, or stands there twice")
            reasons[line], used = reason, True
    if not used:
        fail(f"no program stands below the reason {reason!r}")
    if least < 1:
        fail("the list doesn't say how many programs have a verdict at least")
    return reasons, anywhere, least


def judged(label, answer, reasons, anywhere):
    """What is wrong with this answer, which is None for a verdict."""
    reason = reasons.get(label)
    if reason is None:
        if answer is None or any(it in answer for it in anywhere):
            return None
        return f"{label} got no verdict: {answer}"
    if answer is None:
        return f"{label} gets a verdict now, so take it off the list"
    words = re.escape(reason).replace(re.escape("`..`"), "`[^`]*`")
    return None if re.search(words, answer) else f"{label} has another reason than the list says: {answer}"


def files_of_mir(options, labels):
    """Each program's MIR, by its label."""
    if not labels:
        return {}
    shown = '--starlark:expr=str(target.label) + " " + " ".join([f.path for f in target.output_groups.mir.to_list()])'
    query = ["--output=starlark", shown, "--output_groups=mir", *options, " + ".join(labels)]
    lines = bazel("cquery", *query, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout.splitlines()
    return {label.lstrip("@"): files.split() for label, _, files in (line.partition(" ") for line in lines)}


def first_error(text):
    lines = re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines()
    return next((line for line in lines if "error" in line.lower()), " ".join(lines)[:300] or "nothing was said")


def build(options, labels, group):
    """Builds this of each program as far as it can. Gives those that are done, and what stopped each of the others."""
    with tempfile.TemporaryDirectory() as folder:
        names, events = Path(folder, "labels"), Path(folder, "events")
        names.write_text("\n".join(labels), encoding="utf-8")
        words = ["--norun_validations", "--keep_going", f"--output_groups={group}", *options]
        bazel("build", *words, f"--target_pattern_file={names}", f"--build_event_json_file={events}")
        done, stopped = set(), {}
        for line in events.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            of = event["id"]
            completed = event.get("completed", {})
            # Bazel also calls it a success if a target has no such files, and then the event doesn't name the group.
            if completed.get("success") and any(it["name"] == group for it in completed.get("outputGroup", [])):
                done.add(of["targetCompleted"]["label"].lstrip("@"))
            if "actionCompleted" in of and not event.get("action", {}).get("success"):
                errors = Path(event["action"].get("stderr", {}).get("uri", "").removeprefix("file://"))
                text = errors.read_text(encoding="utf-8", errors="replace") if errors.is_file() else ""
                stopped.setdefault(of["actionCompleted"]["label"].lstrip("@"), first_error(text))
    done &= {*labels}
    return done, {label: stopped.get(label, "a part of it doesn't build") for label in labels if label not in done}


def refusal(root, label, mir):
    """Why the compiler refuses a verdict for this MIR, before anything is proved."""
    with tempfile.NamedTemporaryFile("r", encoding="utf-8") as why:
        name = label.rpartition(":")[2].partition(".")[0]
        words = ["refused", "--crate-name", name, "--output", why.name, *mir]
        asked = subprocess.run([COMPILER, *words], cwd=root, text=True, capture_output=True, stdin=subprocess.DEVNULL)
        return first_error(asked.stderr) if asked.returncode else Path(why.name).read_text(encoding="utf-8").strip() or None


def ask(options, found):
    """Puts the answer for each of these programs in its place: what stopped it, or None for a verdict."""
    done, stopped = build(options, [*found], "mir")
    found |= stopped
    root, mir = said("bazelisk", "info", *options, "execution_root").strip(), files_of_mir(options, sorted(done))
    left = []
    for label in sorted(done):
        if why := refusal(root, label, mir[label]):
            found[label] = why
        else:
            left.append(label)
    print(f"{len(found)} programs asked about, {len(left)} not refused before the proofs", flush=True)
    done, stopped = build(options, left, "verdict")
    found |= stopped | dict.fromkeys(done)


def listed(target):
    """What the target's list says, and the programs to ask about. The third is what is wrong with the list."""
    reasons, anywhere, least = exceptions((RATTLE / "targets" / target / "tests/no_verdict.txt").read_text(encoding="utf-8"))
    programs = sorted(bazel("query", PROVED, stdout=subprocess.PIPE, check=True).stdout.split())
    asked = [label for label in programs if not reasons.get(label, "").startswith(NEVER)]
    if len(asked) < least:
        fail(f"Bazel gives {len(asked)} programs to ask about, and at least {least} have a verdict by the list")
    wrong = [f"{label} is on the list and no proved program" for label in sorted({*reasons} - {*programs})]
    return reasons, anywhere, least, asked, wrong


def write_answers(answers, found):
    """A reason may have several lines, or even be the word verdict."""
    with Path(answers).open("w", encoding="utf-8") as file:
        for label, answer in found.items():
            word = "verdict" if answer is None else json.dumps(answer)
            file.write(f"{label}\t{word}\n")


def main(answers=None, which="1/1"):
    known = re.match(r"[^,]* for ([a-z0-9_]+-[a-z0-9]+),", said(COMPILER, "--version"))
    if not known:
        fail("build/rattle doesn't say which target it is for")
    options = re.search(r"^options: (.*)$", (RATTLE / "targets" / known[1] / "verdict.txt").read_text(encoding="utf-8"), re.M)
    reasons, anywhere, least, asked, wrong = listed(known[1])
    part, parts = map(int, which.split("/"))
    asked = part_of(dict.fromkeys(asked, 1), [], part, parts)

    found = dict.fromkeys(asked, "nobody asked to the end")
    try:
        ask(options[1].split(), found)
    finally:
        if answers:
            write_answers(answers, found)
    return told(known[1], found, reasons, anywhere, least if parts == 1 else 0, wrong)


def read_all(target, *files):
    """Judges the answers of all parts together."""
    reasons, anywhere, least, asked, wrong = listed(target)
    lines = [line.split("\t", 1) for file in files for line in Path(file).read_text(encoding="utf-8").splitlines()]
    times = Counter(label for label, _ in lines)
    wrong += [f"{label} has {times[label]} answers" for label in sorted({*asked} | {*times}) if times[label] != (label in asked)]
    found = {}
    for label, answer in lines:
        if answer == "verdict":
            found[label] = None
        elif answer.startswith('"'):
            found[label] = json.loads(answer)
        else:
            fail(f"unknown answer for {label}: {answer}")
    return told(target, found, reasons, anywhere, least, wrong)


def told(target, found, reasons, anywhere, least, wrong):
    """Prints what is wrong, and whether anything is."""
    wrong += [it for label, answer in found.items() if (it := judged(label, answer, reasons, anywhere))]
    verdicts = [*found.values()].count(None)
    if verdicts < least:
        wrong.append(f"the list says that at least {least} programs have a verdict")
    print(*wrong, f"{verdicts} of {len(found)} programs have a verdict for {target}, {len(wrong)} answers are wrong", sep="\n")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(read_all(*sys.argv[2:]) if sys.argv[1:2] == ["--all"] else main(*sys.argv[1:]))
