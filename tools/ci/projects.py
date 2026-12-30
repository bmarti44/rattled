#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Builds other people's Rattle projects with two compilers, runs their tests, and compares.

    projects.py library SIDE WORK CHECKOUT                       proves the library with one compiler, for all groups
    projects.py build GROUP GROUPS WORK UPSTREAM OURS [fresh]    builds one of GROUPS parts of projects.json
    projects.py compare FOLDER                                   says what differs in the results below FOLDER
    projects.py keep FOLDER RUN                                  keeps what passed with upstream's compiler in RUN's results

UPSTREAM and OURS are checkouts with their compiler in rattle/build/rattle. Each project is at the commit in the list,
and only Rattle itself is replaced. In the list, "skipped" says why a project isn't built, "differs" why it may differ, and
"unread" why Bazel can't read each of its packages. Beside "differs", "lost" names the targets that only upstream's compiler
gets right, or didn't get to before its build broke off. Another one is a fault. A test that fails runs again, and that is a
fault too, with either compiler, even if it passes then.

"patched" says why a project is changed before it is built: a test of its own fails now and then, also with upstream's
compiler, and patches/OWNER-NAME.patch mends that. Both compilers build the same patched files. What passed with upstream's
without the patch has to pass with it, and so has each test that "mended" names, in every run. If nothing shows what passed
before, since the commit is another one too, the output says so. Somebody else has to read each new patch: nothing here
sees a test that it lets return early, or that it has ignored.

A test of a patched project may say "not run:" and pass, though it did nothing. That is a fault too, but for the tests that
"avx512" names, which need AVX-512. Not each of GitHub's machines has that. On one that lacks it they have to pass and say
"not run:", as often with both compilers. There they count as not run, never as passed, and aren't kept.

projects-upstream.json keeps what passed with upstream's compiler, by project, and the run that showed it. A project of
which all passed isn't built with that compiler again, unless the project's commit or patch, upstream's, its compiler,
Bazel or what builds here is another one, or `fresh` asks for it. Only what passed is kept, and only of a green run. The
rest may have failed by chance, so upstream's compiler builds that again each time, with all tests of the project, and with
all else if it is patched. What was kept still counts beside that. So what is kept can only ask more of ours.

This runs other people's code, so it belongs on a machine that nobody needs afterwards. What that code writes goes to
files, since GitHub obeys some lines that a step prints. It can still change the results, its own and those of others, so
they are no evidence against somebody who wants to deceive. A new fault stays hidden behind a "differs" if it only hits
targets that are lost already. And "same" only means that both compilers get the same targets right, so some may fail
with both.
"""

import hashlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from tests import AVX512, all_events, features, is_good, lines_of, results

HERE = Path(__file__).resolve().parent
SIDES = ("upstream", "ours")
NOT_THERE = "the project"  # in place of its targets, if it couldn't be fetched
# Bazel's, if a build or a test failed, or a query left something out. With any other it broke off, or was stopped.
ENDED = ("EXIT CODE 1", "EXIT CODE 3")
BROKE_OFF = 37  # Bazel's exit code if its own server was killed
NOT_RUN = "not run"  # in a target's result, how many of its tests said so
LACKS = "no AVX-512"  # on the machine that builds a project with "avx512"
UNPATCHED = "passed before the patch"  # with the same commit
UNKNOWN = ", and nothing shows what passed before the patch"
TWICE = "a second build"  # beside the targets, if a proof or that server was killed in the first
# Bazel runs a test that fails again, and calls it FLAKY if it passes then. That is a fault too, but shows that it's chance.
# A proof is no test but part of a build, so it has one try.
TRIES = 5
MINUTES = 90  # for one project with one compiler
# Parallel proofs exhausted memory in run 52509833267. Both projects finished on both compilers
# with one action at a time in 52550954099, within the same 90 minutes per compiler.
SERIAL = ("by77er/jm-map", "jrusso1020/rattle-pack")
WHICH = ("commit", "folder", "patch")  # which files of a project are built
GOOD = ("BUILT", "PASSED")  # a FLAKY test passed too, but not at once
FAILED = ("FAILED", "TIMEOUT")  # Bazel's words for a test that ran each time and never passed
NOT_ALL = "not all of it passed"
ALL_MINUTES = 310  # GitHub ends a job after 360
# As in Rattle's own folder, a wildcard passes over what is `manual`.
WANTED = "let all = //... in tests($all) + (kind(' rule$', $all) except attr(tags, '\\bmanual\\b', $all))"


def bazel(folder, log, rattle, minutes, verb, *words, **options):
    command = ["timeout", "--kill-after=1m", f"{minutes}m", "bazelisk", verb, f"--override_module=rattle={rattle}"]
    command += ["--lockfile_mode=off", "--noshow_progress", "--keep_going", *words]
    return subprocess.run(command, cwd=folder, stderr=log, text=True, **options)


def build(folder, checkout, work, name, *, serial=False):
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
        # A proof can run out of memory even on its own. Retry what remains once, one step at a time.
        for retry in False, True:
            alone = ["--jobs=1"] if serial or retry else []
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
    if retry:
        found[TWICE] = {"status": "DONE"}
    subprocess.run(["bazelisk", "clean", "--expunge"], cwd=folder, capture_output=True)
    return found


def build_unknown(known, *words, **options):
    """Ask for every root except the builds that passed. Bazel still builds all of their needed dependencies."""
    global WANTED
    # Leave anything that could be a target pattern or a query operator in the build.
    labels = [
        label for label in known if re.fullmatch(r"//[\w./-]*:[\w./-]+", label) and not label.endswith((":all", ":all-targets"))
    ]
    # Bazel's query is one argument. Ask for everything if the list might exceed the machine's limit.
    if not labels or len(" ".join(labels).encode()) > 64 * 1024:
        return build(*words, **options)
    # Each process builds one project at a time. Our compiler and made_from always see the full query.
    whole = WANTED
    try:
        WANTED = f"({whole}) except set({' '.join(sorted(labels))})"
        found = build(*words, **options)
    finally:
        WANTED = whole
    # If all of them are known, that finds no targets, as in a project that has none. So then it is asked for all.
    return build(*words, **options) if [*found] == ["bazelisk query"] else found


def listed(skipped=False):
    projects = json.loads((HERE / "projects.json").read_text(encoding="utf-8"))
    for project in projects:
        if "patched" in project:
            project["patch"] = hashlib.sha256(patch_of(project).read_bytes()).hexdigest()
    return [project for project in projects if ("skipped" in project) == skipped]


def patch_of(project):
    return HERE / "patches" / f"{project['repository'].replace('/', '-')}.patch"


def patch(project, folder):
    """Changes the project's files if the list says so."""
    if "patched" in project:
        subprocess.run(["git", "-C", folder, "apply", patch_of(project)], check=True, capture_output=True, timeout=60)


def note_not_run(found, log):
    """Notes how often each target of a patched project says that it didn't run a test, from Bazel's output."""
    label = None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("====="):
            start = re.search(r" Test output for (//\S*?):?( \(.*)?$", line)
            label = start and start[1]
        elif line.startswith("not run:") and label in found:
            found[label][NOT_RUN] = found[label].get(NOT_RUN, 0) + 1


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


def run_project(project, known, folder, checkout, work, name):
    """Ask patched projects to show which tests ran. Every build uses the same home, so put the settings away afterwards."""
    options = {"serial": True} if project["repository"] in SERIAL else {}
    settings = work / ".bazelrc" if "patched" in project else None
    try:
        if settings:
            settings.write_text("test --test_output=all\n", encoding="utf-8")
        found = build_unknown(known, folder, checkout, work, name, **options)
    finally:
        if settings:
            settings.unlink(missing_ok=True)
    if settings:
        note_not_run(found, work / f"results/{name}.log")
    return found


def made_from(upstream):
    """What decides what passes with upstream's compiler, but for the projects, GitHub's machine and projects.yml's limits."""
    script = [
        *map(
            inspect.getsource, (bazel, build, build_unknown, fetch, patch, run_project, note_not_run, results, all_events, lines_of)
        ),
        BROKE_OFF,
        NOT_RUN,
        WANTED,
        TRIES,
        MINUTES,
        SERIAL,
    ]
    return {
        "upstream": (upstream / ".git/HEAD").read_text(encoding="utf-8").strip(),
        "compiler": hashlib.sha256((upstream / "rattle/build/rattle").read_bytes()).hexdigest(),
        "bazel": os.environ["USE_BAZEL_VERSION"],
        "script": hashlib.sha256(json.dumps(script).encode()).hexdigest(),
    }


def kept_results():
    file = HERE / "projects-upstream.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"made from": {}, "projects": {}}


def why_again(project, before, now):
    """Why the project has to be built with upstream's compiler again, or nothing if all that it has is kept."""
    kept = before["projects"].get(project["repository"])
    if kept is None:
        return "nothing is kept"
    if other := [name for name in now if before["made from"].get(name) != now[name]]:
        return f"another {', '.join(other)}"
    if other := [name for name in WHICH if kept.get(name) != project.get(name)]:
        return f"another {', '.join(other)}"
    return "" if kept["whole"] else NOT_ALL


def before_patch(project, before):
    """What passed with upstream's compiler before this patch, or nothing if what is kept has the same patch.

    The list is empty if nothing shows it, since another commit or folder is kept, or none.
    """
    kept = before["projects"].get(project["repository"], {})
    other = [name for name in WHICH if kept.get(name) != project.get(name)]
    if not other:
        return None
    return [label for word in GOOD for label in kept[word]] if other == ["patch"] else []


def parts(groups, before, now, fresh=False):
    """The projects of each group, with their numbers in the list. By the time that each took, the groups take as long."""
    found, taken, times = [[] for _ in range(groups)], [0] * groups, []
    for number, project in enumerate(listed()):
        # Every machine must choose the same groups. Only once those are fixed may the processor it got
        # from GitHub decide that a project needs another build too.
        kept = before["projects"].get(project["repository"], {})
        upstream, ours = kept.get("seconds", [300, 300])
        again = fresh or why_again(project, before, now)
        if again == NOT_ALL and "patched" not in project:
            upstream = kept.get("retry seconds", upstream)
        times.append((ours + (upstream if again else 0), number, project))
    for seconds, number, project in sorted(times, key=lambda each: (-each[0], each[1])):
        least = taken.index(min(taken))
        taken[least] += seconds
        found[least].append((number, project))
    return found


def build_library(side, work, checkout):
    """Proves the library, or takes what the job `library` proved, which is in the cache then. Bazel makes what isn't there."""
    begun = time.monotonic()
    shutil.copytree(checkout / "rattle/tests/outside", work / f"library-{side}")
    found = build(work / f"library-{side}", checkout, work, f"library-{side}")
    statuses = " ".join(result["status"] for result in found.values())
    print("library", side, statuses, "in", round(time.monotonic() - begun), "seconds", flush=True)
    # A second build is a note alongside the actual results. The retry still has to finish every target.
    return any(label.startswith("//") for label in found) and all(is_good(it) for label, it in found.items() if label != TWICE)


def drop_damaged(cache):
    """Bazel names a file of its cache by its content's hash, and doesn't look at that again when it takes one."""
    for file in [*files(cache / "cas")]:
        found = hashlib.sha256()
        with file.open("rb") as content:
            while block := content.read(1 << 20):  # a proof may have 900 MB
                found.update(block)
        if found.hexdigest() != file.name:
            print("damaged, so it is made again:", file.name, flush=True)
            file.unlink()


def build_group(group, groups, work, upstream, ours, fresh=False):
    started, checkouts = time.monotonic(), {"upstream": Path(upstream), "ours": Path(ours)}
    before, now = kept_results(), made_from(checkouts["upstream"])
    mine = parts(groups, before, now, fresh)[group]
    (work / "results").mkdir()
    (work / "results/made-from.json").write_text(json.dumps(now, indent=1), encoding="utf-8")
    lacks = {number: "avx512" in project and not features() >= AVX512 for number, project in mine}
    again = {number: why_again(project, before, now) or (LACKS if lacks[number] else "") for number, project in mine}
    if fresh:
        again = dict.fromkeys(again, "asked for")
    # The library comes first, so that no project's time goes into it. The others find it in the cache.
    drop_damaged(work / "cache")
    for side, checkout in checkouts.items():
        if side == "upstream" and not any(again.values()):
            continue
        build_library(side, work, checkout)
    library = set(files(work / "cache"))
    for number, project in mine:
        result = {**project, LACKS: lacks[number]}
        if again[number]:
            result["again"] = again[number]
        kept, known = before["projects"].get(project["repository"], {}), set()
        if again[number] in ("", NOT_ALL, LACKS):
            result["kept"] = {word: kept[word] for word in ("runs", *GOOD)}
        if again[number] == NOT_ALL and "patched" not in project:  # a patched one has to show some of it in each run
            known = {*kept["BUILT"]}  # a test may still fail by chance, so each run asks for it
        if (passed := before_patch(project, before)) is not None:
            result[UNPATCHED] = passed
        for side, checkout in checkouts.items():
            if side == "upstream" and not again[number]:
                continue
            begun = time.monotonic()
            if (begun - started) / 60 > ALL_MINUTES - MINUTES:
                break
            try:
                fetch(project, work / "project")
                patch(project, work / "project")
                folder = work / "project" / project.get("folder", ".")
                result[side] = run_project(project, known if side == "upstream" else (), folder, checkout, work, f"{number}-{side}")
            except (OSError, subprocess.SubprocessError) as error:
                result[side] = {NOT_THERE: {"status": f"NOT BUILT: {error} {getattr(error, 'stderr', '')}"}}
            # What the project added would fill the disk.
            for file in set(files(work / "cache")) - library:
                file.unlink()
            result[f"{side} seconds"] = round(time.monotonic() - begun)
            print(number, side, result[f"{side} seconds"], "seconds,", count(result[side]), flush=True)
            (work / f"results/{number}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


def keep(folder, run):
    """Keeps what passed with upstream's compiler in the results below the folder, which are those of the run.

    What an earlier run showed of the same files stays, so a failure by chance takes nothing away. A red run isn't kept, or it
    would take the place of what shows that it is red.
    """
    made = {file.read_text(encoding="utf-8") for file in Path(folder).rglob("made-from.json")}
    if len(made) != 1:
        raise SystemExit(f"error: {len(made)} accounts of what the results were made from, not 1")
    if not compare(folder):
        raise SystemExit("error: nothing is kept, since the comparison is red")
    now, before = json.loads(made.pop()), kept_results()
    kept = before["projects"] if before["made from"] == now else {}
    for file in Path(folder).rglob("[0-9]*.json"):
        result = json.loads(file.read_text(encoding="utf-8"))
        built = result.get("upstream")
        if not built or NOT_THERE in built or "ours seconds" not in result:
            continue  # it is as it was, or has nothing to keep
        targets = {label: "" if NOT_RUN in found else found["status"] for label, found in built.items() if label.startswith("//")}
        whole = set(targets.values()) <= {*GOOD} and not any(step.startswith("bazelisk ") for step in built)
        old = kept.get(result["repository"], {})
        if any(old.get(name) != result.get(name) for name in WHICH):
            old = {}
        # What this run left out counts too, or `whole` would say more than is kept.
        taken = result.get("kept", {})
        passed = {word: {label for label, status in targets.items() if status == word} | {*taken.get(word, [])} for word in GOOD}
        # A partial run can tell us how long another retry may take. Keep the cost of a full build for
        # the next fresh run, change of script or edit of the project.
        upstream, ours = (result[f"{side} seconds"] for side in SIDES)
        retry = {}
        omitted = set(taken.get("BUILT", ())) - targets.keys()  # build_unknown can fall back to asking for everything
        if result.get("again") == NOT_ALL and omitted and "patched" not in result and "seconds" in old:
            retry = {"retry seconds": upstream}
            upstream = old["seconds"][0]
        kept[result["repository"]] = {
            **{name: result[name] for name in WHICH if name in result},
            "runs": sorted({*old.get("runs", []), *taken.get("runs", []), run}),
            "seconds": [upstream, ours],
            **retry,
            "whole": whole or old.get("whole", False),
            **{word: sorted(passed[word] | {*old.get(word, [])}) for word in GOOD},
        }
    projects = {project["repository"]: kept[project["repository"]] for project in listed() if project["repository"] in kept}
    text = json.dumps({"made from": now, "projects": projects}, indent=1)
    (HERE / "projects-upstream.json").write_text(text + "\n", encoding="utf-8")


def with_upstream(result):
    """What upstream's compiler gets, from this run and from what was kept. What passed once is never less than that."""
    kept = result.get("kept", {})
    return {**result.get("upstream", {}), **{label: {"status": word} for word in GOOD for label in kept.get(word, [])}}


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
    twice, broke_off, by_chance, again, kept, not_run, patched = [], [], [], [], [], [], []
    for project in listed():
        name = project["repository"]
        result = found.get(name, {})
        first, new = result.get("upstream", {}), dict(result.get("ours", {}))
        old = with_upstream(result)
        idle = project.get("avx512", []) if result.get(LACKS) else []
        said = {label: [side.get(label, {}) for side in (first, new)] for label in idle}
        said = {label: [end.get(NOT_RUN) for end in both if end.get("status") == "PASSED"] for label, both in said.items()}
        # Without that line in both, the patch didn't ask, or nothing here sees the line.
        unlike = [label for label, counts in said.items() if None in counts or len(counts) != 2 or counts[0] != counts[1]]
        for label in idle:
            old.pop(label, None)
            new.pop(label, None)
        not_run += [f"{name}: {label}" for label in idle]
        if "patched" in project:
            patched.append(f"{name}: {project['patched']}{UNKNOWN if result.get(UNPATCHED) == [] else ''}")
        silent = sorted({label for side in (first, new) for label in side if NOT_RUN in side[label]} - {*idle})
        if "again" in result:
            again.append(f"{name}: {result['again']}")
        elif "kept" in result:
            kept.append(f"{name}: run {', '.join(result['kept']['runs'])}")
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
        unrun = set()
        if result.get("again") in (NOT_ALL, LACKS) and NOT_THERE not in first:
            # Bazel lists even the tests it was unable to run. A previous pass mustn't hide an incomplete retry.
            tests = set(result["kept"]["PASSED"]) - set(idle)
            unrun = {label for label in tests if first.get(label, {}).get("status") not in ("PASSED", "FLAKY", *FAILED)}
            if unrun:
                whole = False
        if NOT_THERE in {*old, *new} or not whole or codes - {*ENDED}:
            kind, only, good = "not finished", [], [set(), set()]
        kinds[kind].append(f"{name}: upstream {count(old)}, ours {count(new)}")
        kinds[kind] += [f"    only {SIDES[label in good[1]]}: {label}" for label in only[:10]]
        lost = sorted(good[0] - good[1] - {*project.get("lost", [])})
        # Each run has to show these, so a build that broke off isn't enough, nor what was kept if this run built it again.
        asked = {*project.get("mended", []), *project.get("avx512", []), *result.get(UNPATCHED, [])} - {*idle}
        shown = {label for label, target in (first or old).items() if target["status"] in GOOD}
        hurt = sorted(asked - shown if kind != "not finished" else asked & unrun)
        # Code of ours that is wrong only now and then looks like this, and so does a test that needs a patch.
        chances = [{label for label in side if side[label]["status"] == "FLAKY"} for side in (first, new)]
        passed = {label for word in GOOD for label in result.get("kept", {}).get(word, [])}
        chances[0] |= {label for label in passed - {*idle} if first.get(label, {}).get("status") in FAILED}
        if (
            kind not in ("same", "differs")
            or bool(only) != ("differs" in project)
            or lost
            or hurt
            or any(chances)
            or unlike
            or silent
        ):
            wrong.append(f"{name}: {kind}" + (f', though the list says "{project["differs"]}"' if "differs" in project else ""))
            wrong += [f"    {side}: {it[NOT_THERE]['status']}" for side, it in zip(SIDES, (old, new)) if NOT_THERE in it]
            wrong += [f"    lost, and not in the list: {label}" for label in lost]
            wrong += [f"    not right with upstream's compiler and the patch: {label}" for label in hurt]
            wrong += [f"    no test result on retry with upstream's compiler: {label}" for label in sorted(unrun - asked)]
            wrong += [f"    passed without running all of its tests: {label}" for label in silent]
            wrong += [
                f"    without AVX-512, it has to pass and say as often with both compilers that it didn't run: {label}"
                for label in unlike
            ]
            wrong += [
                f"    failed now and then, {side}: {label}" for side, labels in zip(SIDES, chances) for label in sorted(labels)
            ]
        # The kept pass in old may have replaced a failure and its log from this run.
        ours.update(errors(new) - errors({label: result for label, result in first.items() if label not in idle}))
        twice += [f"{name}: {side}" for side, result in zip(SIDES, (old, new)) if TWICE in result]
        by_chance += [f"{name}: {side}: {label}" for side, labels in zip(SIDES, chances) for label in sorted(labels)]
    kinds["errors that only our compiler gives, with the number of projects"] = [
        f"{number} {error}" for error, number in ours.most_common()
    ]
    kinds["built twice, since a proof or Bazel itself was killed"] = twice
    kinds["passed only when they ran again, or only in an earlier run"] = by_chance
    kinds["not run: no AVX-512 on that machine"] = not_run
    kinds["broken off with upstream's compiler, so each target of theirs has to be right with ours or in the list"] = broke_off
    kinds["built only with ours, since all of it passed with upstream's compiler in an earlier run"] = kept
    kinds["built with upstream's compiler again"] = again
    kinds["patched for both compilers"] = patched
    kinds["skipped"] = [f"{project['repository']}: {project['skipped']}" for project in listed(skipped=True)]
    kinds["not as projects.json says"] = wrong
    for kind, lines in kinds.items():
        print(sum(not line.startswith(" ") for line in lines), kind)
        for line in lines:
            print("   ", printable(line))
    return not wrong


if __name__ == "__main__":
    verb, *words = sys.argv[1:] or [""]
    if verb == "build" and (len(words) == 5 or words[5:] == ["fresh"]):
        build_group(int(words[0]), int(words[1]), Path(words[2]), *words[3:5], fresh=len(words) == 6)
    elif verb == "library" and len(words) == 3:
        Path(words[1], "results").mkdir()
        sys.exit(not build_library(words[0], *map(Path, words[1:])))
    elif verb == "compare" and len(words) == 1:
        sys.exit(not compare(words[0]))
    elif verb == "keep" and len(words) == 2:
        keep(*words)
    else:
        sys.exit(__doc__)
