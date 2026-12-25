#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Builds other people's Rattle projects with two compilers, runs their tests, and compares.

    projects.py build GROUP GROUPS WORK UPSTREAM OURS    builds every GROUPS-th project of projects.json
    projects.py compare FOLDER                           says what differs in the results below FOLDER

UPSTREAM and OURS are checkouts with their compiler in rattle/build/rattle. Each project is at the commit in the list,
and only Rattle itself is replaced. In the list, "skipped" says why a project isn't built, and "differs" why it may differ.
Beside that, "lost" is how many targets only upstream's compiler gets right, and more of them are a fault.

This runs other people's code, so it belongs on a machine that nobody needs afterwards. What that code writes goes to
files, since GitHub obeys some lines that a step prints. It can still change the results, its own and those of others, so
they are no evidence against somebody who wants to deceive. A new fault that loses no further target stays hidden behind a
"differs". And "same" only means that both compilers get the same targets right, so some may fail with both.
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
MINUTES = 60  # for one project with one compiler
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
        events.write_text("", encoding="utf-8")
        verb = "test" if "PASSED" in hoped.values() else "build"
        options = [f"--target_pattern_file={names}", f"--build_event_json_file={events}", f"--disk_cache={work / 'cache'}"]
        ended = bazel(folder, log, rattle, MINUTES, verb, *options, stdout=log).returncode
    found = results(events, hoped, ended)
    subprocess.run(["bazelisk", "clean", "--expunge"], cwd=folder, capture_output=True)
    return found


def listed():
    projects = json.loads((HERE / "projects.json").read_text(encoding="utf-8"))
    return [project for project in projects if "skipped" not in project]


def fetch(project, folder):
    def git(*words):
        subprocess.run(["git", "-C", folder, *words], check=True, capture_output=True, timeout=900)

    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    git("init", "--quiet", f"--object-format={'sha256' if len(project['commit']) == 64 else 'sha1'}")
    git("fetch", "--quiet", "--depth=1", f"https://github.com/{project['repository']}", project["commit"])
    git("checkout", "--quiet", "FETCH_HEAD")


def build_group(group, groups, work, upstream, ours):
    started, checkouts = time.monotonic(), {"upstream": Path(upstream), "ours": Path(ours)}
    (work / "results").mkdir()
    # This proves the library first, so that no project's time goes into it. The others find it in the cache.
    for side, checkout in checkouts.items():
        shutil.copytree(checkout / "rattle/tests/outside", work / f"library-{side}")
        found = build(work / f"library-{side}", checkout, work, f"library-{side}")
        print("library", side, *(result["status"] for result in found.values()), flush=True)
    library = set(files(work / "cache"))
    for number, project in list(enumerate(listed()))[group::groups]:
        result = dict(project)
        for side, checkout in checkouts.items():
            before = time.monotonic()
            if (before - started) / 60 > ALL_MINUTES - MINUTES:
                break
            try:
                fetch(project, work / "project")
                folder = work / "project" / project.get("folder", ".")
                result[side] = build(folder, checkout, work, f"{number}-{side}")
            except (OSError, subprocess.SubprocessError) as error:
                result[side] = {"the project": {"status": f"NOT BUILT: {error} {getattr(error, 'stderr', '')}"}}
            # What the project added would fill the disk.
            for file in set(files(work / "cache")) - library:
                file.unlink()
            result[f"{side} seconds"] = round(time.monotonic() - before)
            print(number, side, result[f"{side} seconds"], "seconds,", count(result[side]), flush=True)
            (work / f"results/{number}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


def files(folder):
    return (file for file in folder.rglob("*") if file.is_file())


def count(found):
    targets = [result for label, result in found.items() if label.startswith("//")]
    return f"{sum(map(is_good, targets))} of {len(targets)} good"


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
    for project in listed():
        name = project["repository"]
        old, new = (found.get(name, {}).get(side, {}) for side in SIDES)
        good = [{label for label in side if label.startswith("//") and is_good(side[label])} for side in (old, new)]
        only = sorted(good[0] ^ good[1])
        kind = "differs" if only else "same" if good[0] else "upstream can't"
        if not (old and new):
            kind, only, good = "not finished", [], [set(), set()]
        kinds[kind].append(f"{name}: upstream {count(old)}, ours {count(new)}")
        kinds[kind] += [f"    only {SIDES[label in good[1]]}: {label}" for label in only[:10]]
        lost = len(good[0] - good[1])
        expected = kind in ("same", "differs") and bool(only) == ("differs" in project) and lost <= project.get("lost", 0)
        if not expected:
            wrong.append(
                f"{name}: {kind}, {lost} lost"
                + (f', though the list says {project["lost"]}, "{project["differs"]}"' if "differs" in project else "")
            )
        ours.update(errors(new) - errors(old))
    kinds["errors that only our compiler gives, with the number of projects"] = [
        f"{number} {error}" for error, number in ours.most_common()
    ]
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
