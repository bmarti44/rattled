#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Builds other people's Rattle projects with two compilers, runs their tests, and compares.

    projects.py build GROUP GROUPS WORK UPSTREAM OURS    builds every GROUPS-th project of projects.json
    projects.py compare FOLDER                           says what differs in the results below FOLDER

UPSTREAM and OURS are checkouts with their compiler in rattle/build/rattle. Each project is at the commit in the list,
and only Rattle itself is replaced. In the list, "skipped" says why a project isn't built, "differs" why it may differ, and
"unread" why Bazel can't read each of its packages. Beside "differs", "lost" names the targets that only upstream's compiler
gets right, or didn't get to before its build broke off. Another one is a fault. A test that fails runs again. If it passes
then with ours, and passed at once with upstream's, that is a fault too, unless "by chance" names it.

This runs other people's code, so it belongs on a machine that nobody needs afterwards. What that code writes goes to
files, since GitHub obeys some lines that a step prints. It can still change the results, its own and those of others, so
they are no evidence against somebody who wants to deceive. A new fault stays hidden behind a "differs" if it only hits
targets that are lost already. And "same" only means that both compilers get the same targets right, so some may fail
with both.
"""

import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from tests import is_good, results

HERE = Path(__file__).resolve().parent
SIDES = ("upstream", "ours")
NOT_THERE = "the project"  # in place of its targets, if it couldn't be fetched
# Bazel's, if a build or a test failed, or a query left something out. With any other it broke off, or was stopped.
ENDED = ("EXIT CODE 1", "EXIT CODE 3")
BROKE_OFF = 37  # Bazel's exit code if its own server was killed
TWICE = "a second build"  # beside the targets, if a proof or that server was killed in the first
# Some projects' tests fail by chance. So Bazel runs one that fails again, and calls it FLAKY if it passes then. A proof is
# no test but part of a build, so it has one try.
TRIES = 5
MINUTES = 90  # for one project with one compiler
ALL_MINUTES = 310  # GitHub ends a job after 360
# As in Rattle's own folder, a wildcard passes over what is `manual`.
WANTED = "let all = //... in tests($all) + (kind(' rule$', $all) except attr(tags, '\\bmanual\\b', $all))"


def bazel(folder, log, rattle, minutes, verb, *words, **options):
    command = ["timeout", "--kill-after=1m", f"{minutes}m", "bazelisk", verb, f"--override_module=rattle={rattle}"]
    command += ["--lockfile_mode=off", "--noshow_progress", "--keep_going", *words]
    return subprocess.run(command, cwd=folder, stderr=log, text=True, **options)


def build(folder, checkout, work, name):
    """Bazel's result for each target of the module in the folder. Its output goes to NAME.log."""
    rattle, events, names = checkout / "rattle", work / "events.json", work / "targets"
    with (work / f"results/{name}.log").open("w", encoding="utf-8") as log:
        query = bazel(folder, log, rattle, 10, "query", "--output=label_kind", WANTED, stdout=subprocess.PIPE)
        kinds = dict(reversed(line.split(" rule ")) for line in query.stdout.splitlines() if " rule " in line)
        hoped = {label: "PASSED" if kind.endswith("_test") else "BUILT" for label, kind in kinds.items()}
        if not hoped:
            return {"bazelisk query": {"status": "NO TARGETS"}}
        names.write_text("\n".join(hoped), encoding="utf-8")
        verb = "test" if "PASSED" in hoped.values() else "build"
        options = [f"--target_pattern_file={names}", f"--build_event_json_file={events}", f"--disk_cache={work / 'cache'}"]
        options += [f"--flaky_test_attempts={TRIES}"] if verb == "test" else []
        before = time.monotonic()
        # What is killed for lack of memory is chance. So what is left then builds again, one step at a time.
        for alone in [], ["--jobs=1"]:
            events.write_text("", encoding="utf-8")
            said = Path(log.name).stat().st_size
            left = MINUTES - int((time.monotonic() - before) / 60)
            ended = bazel(folder, log, rattle, max(left, 1), verb, *options, *alone, stdout=log).returncode
            killed = ended == BROKE_OFF or b"failed: (Killed)" in Path(log.name).read_bytes()[said:]
            if not killed:
                break
    found = results(events, hoped, ended)
    if killed:
        found["bazelisk test"] = {"status": "KILLED TWICE"}
    if query.returncode:
        found["bazelisk query"] = {"status": f"EXIT CODE {query.returncode}"}
    if alone:
        found[TWICE] = {"status": "DONE"}
    subprocess.run(["bazelisk", "clean", "--expunge"], cwd=folder, capture_output=True)
    return found


def listed(skipped=False):
    projects = json.loads((HERE / "projects.json").read_text(encoding="utf-8"))
    return [project for project in projects if ("skipped" in project) == skipped]


def fetch(project, folder):
    def git(*words):
        subprocess.run(["git", "-C", folder, *words], check=True, capture_output=True, timeout=900)

    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    git("init", "--quiet", f"--object-format={'sha256' if len(project['commit']) == 64 else 'sha1'}")
    words = ("fetch", "--quiet", "--depth=1", f"https://github.com/{project['repository']}", project["commit"])
    try:
        git(*words)
    except subprocess.SubprocessError:  # sometimes GitHub doesn't answer
        time.sleep(60)
        git(*words)
    git("checkout", "--quiet", "FETCH_HEAD")


def build_group(group, groups, work, upstream, ours):
    started, checkouts = time.monotonic(), {"upstream": Path(upstream), "ours": Path(ours)}
    (work / "results").mkdir()
    # This proves the library first, so that no project's time goes into it. The others find it in the cache.
    for side, checkout in [("ours", checkouts["ours"])]:
        shutil.copytree(checkout / "rattle/tests/outside", work / f"library-{side}")
        found = build(work / f"library-{side}", checkout, work, f"library-{side}")
        print("library", side, *(result["status"] for result in found.values()), flush=True)
    library = set(files(work / "cache"))
    for number, project in list(enumerate(listed()))[group::groups]:
        result = dict(project)
        for side, checkout in [("ours", checkouts["ours"])]:
            before = time.monotonic()
            if (before - started) / 60 > ALL_MINUTES - MINUTES:
                break
            try:
                fetch(project, work / "project")
                folder = work / "project" / project.get("folder", ".")
                for file, old, new in project["replace"]:
                    text = (folder / file).read_text(encoding="utf-8")
                    if text.count(old) != 1:
                        raise OSError(f"{file} has {text.count(old)} times: {old}")
                    (folder / file).write_text(text.replace(old, new), encoding="utf-8")
                changed = subprocess.run(["git", "-C", folder, "diff"], check=True, capture_output=True, text=True).stdout
                (work / f"results/{number}-changed.log").write_text(changed, encoding="utf-8")
                result[side] = build(folder, checkout, work, f"{number}-{side}")
            except (OSError, subprocess.SubprocessError) as error:
                result[side] = {NOT_THERE: {"status": f"NOT BUILT: {error} {getattr(error, 'stderr', '')}"}}
            # What the project added would fill the disk.
            for file in set(files(work / "cache")) - library:
                file.unlink()
            result[f"{side} seconds"] = round(time.monotonic() - before)
            print(number, side, result[f"{side} seconds"], "seconds,", count(result[side]), flush=True)
            (work / f"results/{number}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


def files(folder):
    return (file for file in folder.rglob("*") if file.is_file())


def is_right(result):
    return is_good(result) or result["status"] == "FLAKY"


def count(found):
    targets = [result for label, result in found.items() if label.startswith("//")]
    return f"{sum(map(is_right, targets))} of {len(targets)} good"


def errors(found):
    """The kinds of error in the logs of what failed, without the names in them."""
    lines = {line for result in found.values() for line in result.get("log", []) if line.startswith("error: ")}
    return {re.sub(r"`[^`]*`", "`..`", line) for line in lines}


def printable(line):
    """The line without what GitHub, a terminal or Markdown could obey."""
    return re.sub(r"[^\w /:.,+-]", "?", line, flags=re.ASCII)


def compare(folder):
    """Says what only one of the compilers gets right, and which errors only ours gives. True if all of it was expected."""
    built = [json.loads(file.read_text(encoding="utf-8")) for file in Path(folder).rglob("[0-9]*.json")]
    found = {result["repository"]: result for result in built}
    kinds, ours, wrong = {"same": [], "differs": [], "upstream can't": [], "not finished": []}, Counter(), []
    twice, broke_off, by_chance = [], [], []
    for project in listed():
        name = project["repository"]
        old, new = (found.get(name, {}).get(side, {}) for side in SIDES)
        targets = [{label for label in side if label.startswith("//")} for side in (old, new)]
        good = [{label for label in labels if is_right(side[label])} for labels, side in zip(targets, (old, new))]
        # What upstream's compiler had no time or memory for may be right with it, so ours has to answer for that too.
        if old.get("bazelisk test", {"status": ENDED[0]})["status"] not in ENDED:
            broke_off.append(name)
            good[0] = targets[0]
        only = sorted(good[0] ^ good[1])
        kind = "upstream can't" if not good[0] else "differs" if only else "same"
        steps = (old, "bazelisk query"), (new, "bazelisk query"), (new, "bazelisk test")
        codes = {side[step]["status"] for side, step in steps if step in side}
        unread = "bazelisk query" in {*old, *new}
        whole = targets[0] == targets[1] and targets[0] and unread == ("unread" in project)
        if NOT_THERE in {*old, *new} or not whole or codes - {*ENDED}:
            kind, only, good = "not finished", [], [set(), set()]
        kinds[kind].append(f"{name}: upstream {count(old)}, ours {count(new)}")
        kinds[kind] += [f"    only {SIDES[label in good[1]]}: {label}" for label in only[:10]]
        lost = sorted(good[0] - good[1] - {*project.get("lost", [])})
        # Code of ours that is wrong only now and then looks like this.
        chances = [{label for label in side if side[label]["status"] == "FLAKY"} for side in (old, new)]
        shaky = sorted(chances[1] - chances[0] - {*project.get("by chance", [])})
        if kind not in ("same", "differs") or bool(only) != ("differs" in project) or lost or shaky:
            wrong.append(f"{name}: {kind}" + (f', though the list says "{project["differs"]}"' if "differs" in project else ""))
            wrong += [f"    lost, and not in the list: {label}" for label in lost]
            wrong += [f"    failed at first with ours alone, and not in the list: {label}" for label in shaky]
        ours.update(errors(new) - errors(old))
        twice += [f"{name}: {side}" for side, result in zip(SIDES, (old, new)) if TWICE in result]
        by_chance += [f"{name}: {side}: {label}" for side, labels in zip(SIDES, chances) for label in sorted(labels)]
    kinds["errors that only our compiler gives, with the number of projects"] = [
        f"{number} {error}" for error, number in ours.most_common()
    ]
    kinds["built twice, since a proof or Bazel itself was killed"] = twice
    kinds["passed only when they ran again"] = by_chance
    kinds["broken off with upstream's compiler, so each target of theirs has to be right with ours or in the list"] = broke_off
    kinds["skipped"] = [f"{project['repository']}: {project['skipped']}" for project in listed(skipped=True)]
    kinds["not as projects.json says"] = wrong
    for kind, lines in kinds.items():
        print(sum(not line.startswith(" ") for line in lines), kind)
        for line in lines:
            print("   ", printable(line))
    return not wrong


if __name__ == "__main__":
    verb, *words = sys.argv[1:] or [""]
    if verb == "build" and len(words) == 5:
        build_group(int(words[0]), int(words[1]), Path(words[2]), *words[3:])
    elif verb == "compare" and len(words) == 1:
        sys.exit(not compare(words[0]))
    else:
        sys.exit(__doc__)
