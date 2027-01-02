#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Has Bazel build and run its tests on ARM64, with build/whole, the whole compiler for ARM64. On a Mac that is build/rattle.

run.py GROUP PART/PARTS    writes results-GROUP-PART.json, ran-GROUP-PART.json and profiles of Bazel
run.py --all GROUP,... RAN...    reads the second file of every part of these groups. It is an error if a part is missing,
                                 if a test is in no part or in two, or ran less often than is said here. It writes
                                 seconds.txt

GROUP is one of these:
  programs    each test that runs a program, those of the compiler's own crates and of the tools too
  compiler    only the programs of the compiler's tests, in the disposable copy of ./dev check --mac-compiler
  diagnostics each errors_test on a Mac, compared with its recorded compiler output
  others      the other tests of FOLDERS, which run the compiler or prove something, and all that need this machine.
              The compiler's own errors_test cases run here too. What proves the compiler isn't here.
  variants    the longest of those others, alone. Each part takes some of its programs

For all but a few programs this script turns off verdicts in the rules of this checkout. That saves days of proofs and lets
the compiler with plain loads build programs that start threads. A verdict for one needs the compiler with ordered loads.

ARM64 may order the accesses of threads otherwise each time. So a test that starts one runs 200 times. The slowest run
less often, as FEWER says. They run as often again as build/whole.ordered builds them, whose programs load in order.
barriers.py then looks for each barrier in those programs. They have no verdict either, so of those programs only `counter`
runs here in the build that the theorem is for, once, in `//tests/verdict:programs_test`. A Mac has nothing that tells which
tests start a thread. So there each runs once, and ../../aarch64-macos/tests/threads.py repeats those that it lists.

What can't pass is in missing.txt, or in ../../aarch64-macos/tests/missing.txt for a Mac, with the reason, and an error if
it passes now. Each needs its own failed test or build. Where the reason begins with `error: `, the test or a
failed action of that build has to say that. A timeout or a missing result never counts as a refusal.
"""

import gzip
import json
import os
import re
import sys
import zlib
from collections import Counter
from itertools import count as numbers
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import mkdtemp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "tools/ci"))
import variant_shards  # noqa: E402
from tests import OTHER_TARGETS, RATTLE, WEIGHT, all_events, get_gdb, is_good, lines_of, own_results, part_of, query, report, value  # noqa: E402

ON_MACOS = sys.platform == "darwin"
# The tests' scripts need these, which a Mac lacks. Homebrew's are for the tests alone, which get them from SHELL.
GNU, SHELL = ("bash", "coreutils", "findutils", "gawk", "gnu-sed", "grep"), HERE.parents[1] / "aarch64-macos/tests/shell.sh"
HOMEBREW = Path("/opt/homebrew")
MISSING = HERE.parents[1] / "aarch64-macos/tests/missing.txt" if ON_MACOS else HERE / "missing.txt"
# tests.yml proves the others, on x86-64, which takes less time.
ALL = f"//... except ({' + '.join(OTHER_TARGETS)})"
# How long each test takes, with all its repeats. It only divides the tests between machines: a wrong number makes one of
# them slow, and leaves no test out. `--all` writes it anew. Without this file the time limits divide them.
SECONDS = MISSING.with_name("seconds.txt")
BUILD = 8  # about what it takes to build one
# Programs with foreign code that ask for a verdict all the same, and the tests of what a release has. All need the library's
# proof, so one part has them all.
WITH_PROOFS = "kind('_test rule$', rdeps(//..., attr(proved, 1, kind('^_conditional_binary rule$', //...)) + //bazel:release, 1))"
LIBRARYS_PROOF = 2400
# Two crate tests link the Rust prover. Give them one Bazel so it compiles those crates once.
# Count only crate tests here. Most program tests have a path through an unused choice of compiler.
WITH_PROVER = "kind('^_crate_test rule$', rdeps(//..., //compiler/antt-facade))"
BUILD_PROVER = 900 if ON_MACOS else 570  # seconds of Rust compilation in the profiles for each machine
FOLDERS = ("//targets/aarch64-linux/tests", "//tests/", "//library/", "//examples/")
# What these prove is what they test. For the others Bazel would prove much that they don't.
PROOFS = ("_theorem_test", "_checked_test", "_proves_test", "_verdict_test")
# The first compares a program that `rattle verdict` makes with Bazel's, so Bazel has to make it so too. The others are
# programs of the build that the theorem about a process is for.
AS_PROVED = (
    "//tests/release:run_test",
    "//tests/programs/cat:cat.baseline_test",
    "//tests/programs/head:head.baseline_test",
    "//tests/programs/inputs/variable:variable.baseline_test",
)
# On one machine this takes three hours.
LONG = "//tests/programs:variants_test"
# It makes small disks. Some machines let nobody do that, such as those with Ubuntu 24.04 as it comes, and there it has to be told.
# The workflow macOS always runs it with them, on x86-64.
WITH_DISKS = "//tests/release:kept_in_full_test"
IN_ORDER = "//targets/aarch64-linux/tests/in_order:in_order"
TIMES = 200
# These take about 30 seconds or more, up to 12 minutes. Each runs as often as fits into about ten minutes. That is written
# down here, not measured each time, or it would depend on what else runs on the machine.
FEWER = {
    "//compiler/driver/tests:driver_tests_run": 20,
    "//compiler/backend/passes/quick-specialize/tests/stack:specialized_stack_test": 9,
    "//compiler/backend/passes/quick-specialize/tests/locals:specialized_locals_test": 5,
    "//compiler/backend/build/objects/tests/threads:fuel_threads_test": 2,
    "//compiler/backend/passes/quick-specialize/tests/declared:specialized_declared_test": 1,
    "//examples/ray_tracer/demo:run_test": 1,
}
# More than there are processors, so that tests that only wait run beside others. By itself a test still takes a whole one.
JOBS = 16
NUMBER = numbers(1)
SPENT = Counter()  # seconds in all runs of each test, which run side by side
NEVER = "never run here: "
PART = "resources:cpu:"  # the tag of a test that takes less than a processor
NEVER_IN = "all in "


def missing():
    """The reason for each test of the list, and the folders whose tests never run here."""
    found, folders, reason = {}, [], None
    for line in MISSING.read_text(encoding="utf-8").splitlines():
        if line.startswith("== "):
            reason = line[3:]
        elif line.startswith(NEVER_IN):
            folders.append(line.removeprefix(NEVER_IN).removesuffix("..."))
        elif line.startswith("//"):
            found[line] = reason
    return found, tuple(folders)


def runs_program(rule):
    if rule["name"] in AS_PROVED:
        return False
    return rule["ruleClass"] in ("_run_test", "_crate_test", "interpreter_test") or "runs_program" in value(rule, "tags")


def only_here(rule):
    """No other machine can run it. tests.py leaves those to this."""
    return any("cpu:aarch64" in it for it in value(rule, "target_compatible_with"))


def in_others(rule):
    """Check the compiler's own diagnostics too, such as the errors of its borrow checker."""
    return not runs_program(rule) and (rule["name"].startswith(FOLDERS) or rule["ruleClass"] == "_errors_test" or only_here(rule))


def may_have_threads(rule):
    """Not the compiler's own threads, which a script or an interpreter_test would start."""
    return rule["ruleClass"] in ("_run_test", "_crate_test", "sh_test") and runs_program(rule)


def change(file, old, new):
    """Changes the one place where `file` has this text."""
    text = (RATTLE / file).read_text(encoding="utf-8")
    if (times := text.count(old)) != 1:
        sys.exit(f"error: {file} has `{old}` {times} times, not once\n  Correct without_verdicts in {Path(__file__).name}")
    (RATTLE / file).write_text(text.replace(old, new), encoding="utf-8")


def without_verdicts():
    """Changes the rules in this checkout: what would get a verdict is only linked, and takes the baseline generator."""
    # The checks of its tests, its proof, and the verdict. tools/dev/test_without_verdicts.py says which lines these are.
    for asks in (
        "[ProofInfo].checks if ctx.attr.proved and ctx.attr.with_tests else []",
        "_prove(ctx, is_program = True) if ctx.attr.proved else None",
        "    crate = program.crate\n    if ctx.attr.proved:",
    ):
        change("bazel/rules.bzl", asks, asks.replace("ctx.attr.proved", "False"))
    change("bazel/rules.bzl", 'words.append("--no-fallback")', "pass")
    # A program without a verdict says why it ends, in words that differ. One with axioms still gets a proof, and says nothing.
    silent = '"//tests:silent.txt" if kwargs.get("proved", True)'
    change("tests/defs.bzl", silent, silent.replace(" if", ' if kwargs.get("axioms") else None if', 1))


def allows_disks():
    """Whether anybody may make a file system of their own here. kept.sh asks the same."""
    if not which("unshare"):  # and no answer isn't a no
        sys.exit("error: can't ask whether this machine allows small disks, since it has no unshare\n  Install util-linux")
    return run(["unshare", "--user", "--map-root-user", "--mount", "true"], capture_output=True).returncode == 0


def get_gnu(install=True):
    """Installs GNU's tools on a Mac. Bazel gets the PATH of its steps, so that nothing it builds can use them."""
    if install and run(["brew", "install", "--quiet", *GNU]).returncode:
        sys.exit("error: Homebrew gave us no GNU tools, which the tests' scripts need\n  Try again")
    if not install and any(not (HOMEBREW / "opt" / name).is_dir() for name in GNU):
        sys.exit(f"error: the tests need Homebrew's {' '.join(GNU)}")
    path = re.search(r"--action_env=PATH=(\S+)", (RATTLE / ".bazelrc").read_text(encoding="utf-8"))[1]
    own = Path(mkdtemp())
    (own / "bazelisk").symlink_to(which("bazelisk"))
    os.environ["PATH"] = f"{path}:{own}"
    tools = {file.name for name in GNU for file in (HOMEBREW / "opt" / name).glob("libexec/gnubin/*")} | {"bash"}
    for tool in sorted(tools):
        if (found := which(tool)) and Path(found).resolve().is_relative_to(HOMEBREW):
            sys.exit(f"error: what Bazel builds could use {found}, which is only for the tests\n  Correct PATH in rattle/.bazelrc")


def test(labels, *options):
    """Each test's result, and each build that failed."""
    if not labels:
        return {}
    names, events = Path("targets").resolve(), Path("events.json").resolve()
    names.write_text("\n".join(labels), encoding="utf-8")
    events.write_text("", encoding="utf-8")
    command = ["bazelisk", "test", "--noshow_progress", *options, *([f"--run_under={SHELL}"] if ON_MACOS else [])]
    profile = Path(f"profile-{next(NUMBER)}.gz").resolve()  # where the time went, for chrome://tracing
    command.append(f"--profile={profile}")
    ended = run([*command, f"--target_pattern_file={names}", f"--build_event_json_file={events}"], cwd=RATTLE).returncode
    found = outcomes(events, labels, ended, options)
    SPENT.update({label: found[label].get("seconds", 0) for label in labels})
    for package, took in long_proofs(profile):
        if first := next((label for label in sorted(labels) if label.startswith(f"{package}:")), None):
            SPENT[first] += took
    return found


def outcomes(events, labels, ended, options=()):
    """How often each test actually ran, and which failed actions prevented a test from being built."""
    found = own_results(events, dict.fromkeys(labels, "PASSED"), ended, options)
    # An owner can have several failing actions. Only the exact child in the event graph explains a missing result.
    failed, children = {}, {}
    for event in all_events(events):
        if (action := event.get("action")) and not action.get("success"):
            which = event["id"]["actionCompleted"]
            if which.get("label"):
                failed[json.dumps(which, sort_keys=True)] = {"log": lines_of(action.get("stderr"))[:40]}
        if (summary := event.get("testSummary")) and (label := event["id"]["testSummary"]["label"]) in labels:
            found[label]["runs"] = int(summary.get("totalRunCount", 0))
        if event.get("completed", {}).get("failureDetail"):
            label = event["id"]["targetCompleted"]["label"]
            if label in labels:
                actions = [child["actionCompleted"] for child in event.get("children", []) if "actionCompleted" in child]
                children[label] = [json.dumps(action, sort_keys=True) for action in actions]
    for label, actions in children.items():
        found[label]["actions"] = [failed[key] for key in actions if key in failed]
    return found


def long_proofs(profile):
    """The package of each theorem that took over five minutes, and its seconds."""
    try:
        with gzip.open(profile, "rt", encoding="utf-8") as file:
            events = json.load(file)["traceEvents"]
    except (OSError, EOFError, ValueError, KeyError, TypeError, zlib.error):  # it only tells the next run how to divide
        return
    if not isinstance(events, list):
        return
    for event in events:
        try:
            if event["args"]["mnemonic"] != "RattleTheorem":
                continue
            took = event["dur"] / 1e6
            package = re.search(r"//[^:]*", event["name"])
        except (KeyError, TypeError, OverflowError):
            continue
        if package and 300 < took < float("inf"):
            yield package[0], took


def take(compiler, name="rattle"):
    """Has Bazel build with this one, or gives it another name in `build`."""
    run(["install", f"build/{compiler}", f"build/{name}"], cwd=RATTLE, check=True)


def repeat(counts, options):
    """The results of tests that each run as often as `counts` says."""
    # Bazel takes the last pattern that a label matches.
    fewer = [f"--runs_per_test={re.escape(label)}$@{count}" for label, count in counts.items() if label in FEWER]
    return test([*counts], *options, f"--jobs={JOBS}", f"--runs_per_test={TIMES}", *fewer)


def program(label):
    return RATTLE / "bazel-bin" / label.removeprefix("//").replace(":", "/")


def programs_of(rule):
    """The files that a test runs, or some of them for a script."""
    names = [value(rule, name) for name in ("program", "harness", "io_harness", "data")]
    labels = [label for name in names for label in ([name] if isinstance(name, str) else name)]
    return [file for file in (program(label) for label in labels if label.startswith("//")) if file.is_file()]


def in_order(counts, options, rules):
    """The results of tests that start threads, as the compiler with ordered loads builds them, and of what tests that one."""
    take("whole.ordered")
    found = repeat(counts, options)
    built = run(["bazelisk", "build", "--noshow_progress", "--norun_validations", IN_ORDER], cwd=RATTLE).returncode == 0
    is_right = built and run(["timeout", "600", program(IN_ORDER)]).returncode == 0  # it takes ten seconds
    found[IN_ORDER] = {"status": "PASSED" if is_right else "FAILED"}
    files = {program(IN_ORDER), *(file for label in counts for file in programs_of(rules[label]))}
    has_all = built and run([HERE / "barriers.py", *sorted(files)]).returncode == 0
    found["the barriers"] = {"status": "PASSED" if has_all else "FAILED"}
    take("whole")
    return {f"{label} with ordered loads": result for label, result in found.items()}


def why_not(label, reason, found):
    """What is wrong with a test of the list, or None."""
    result = found[label]
    if is_good(label, result):
        return "IT PASSES, so take it off missing.txt"
    status = found.get("bazelisk test", {}).get("status", "EXIT CODE 0")
    if status not in ("EXIT CODE 1", "EXIT CODE 3"):
        return f"Bazel gave {status} instead of a build or test failure"
    evidence = result.get("actions", [])
    if result["status"] == "FAILED" and result.get("runs"):
        evidence = [result]
    elif result["status"] not in ("NO RESULT", "FAILED_TO_BUILD") or not evidence:
        return f"{result['status']} without a failure of this test or its build"
    if reason.startswith("error: "):
        words = re.escape(reason).replace(re.escape("`..`"), "`[^`]*`")
        said = [line for item in evidence for line in item.get("log", [])]
        if not any(re.search(words, line) for line in said):
            return "FAILED for another reason than missing.txt says"
    return None


def seconds(rules, together, prover=frozenset()):
    """How many seconds all runs of each test take, how many if they run side by side, and whether nothing else can then."""
    lines = (line.split() for line in SECONDS.read_text(encoding="utf-8").splitlines() if not line.startswith("#"))
    measured = {label: float(number) for number, label in lines}
    found = {}
    for label, rule in rules.items():
        # For a new one it is a guess by its time limit, and what took under five seconds isn't in the file.
        guess = {"short": 2}.get(limit := value(rule, "timeout") or "short", 5 * WEIGHT[limit])
        alone = any(tag == "exclusive" or re.fullmatch(r"cpu:([4-9]|\d\d+)", tag) for tag in value(rule, "tags"))
        took = measured.get(label, guess)
        if part := next((tag for tag in value(rule, "tags") if tag.startswith(PART)), None):
            took *= float(part.removeprefix(PART))
        side_by_side = runs_program(rule) and FEWER.get(label) != 1
        found[label] = (took + BUILD, took / 4 if side_by_side else took, alone)
    for members, cost in ((together, LIBRARYS_PROOF), (prover, BUILD_PROVER)):
        if members:
            label = min(members)
            took, least, alone = found[label]
            found[label] = (took + cost, least, alone)
    return found


def lasts(tests):
    """About how long these take on four processors."""
    beside = [(took, least) for took, least, alone in tests if not alone]
    return sum(took for took, _, alone in tests if alone) + max(
        sum(took for took, _ in beside) / 4, max((least for _, least in beside), default=0)
    )


def divide(weights, parts, together=frozenset(), prover=frozenset()):
    """The labels of each part, from what `seconds` says of each test.

    The tests of a folder stay together, as do those that need the library's proof and those that build the prover.
    A test that takes a third of a part can go by itself. The heavy folders go first, each to where it ends first. The light ones
    fill the parts up in the order of names.
    """
    share, folders = lasts(weights.values()) / parts, {}
    if together & prover:
        together = together | prover
    for label in sorted(weights):
        if label in together:
            folder = "together"
        elif label in prover:
            folder = "prover"
        else:
            folder = label if lasts([weights[label]]) > share / 3 else label.split(":")[0]
        folders.setdefault(folder, []).append(label)
    takes = {folder: lasts([weights[label] for label in labels]) for folder, labels in folders.items()}
    heavy = sorted((folder for folder in folders if takes[folder] > share / 20), key=lambda it: (-takes[it], it))
    chosen = [[] for _ in range(parts)]
    for folder in [*heavy, *(it for it in folders if it not in heavy)]:
        ends = [lasts([weights[label] for label in [*labels, *folders[folder]]]) for labels in chosen]
        fits = [it for it in range(parts) if ends[it] <= share] if folder not in heavy else []
        chosen[fits[0] if fits else ends.index(min(ends))] += folders[folder]
    return chosen


def wrong_with(parts, groups):
    """What is wrong with all parts of a run together, from what each says that it ran."""
    yield from (f"nobody expected the group `{group}`" for group in sorted({it["group"] for it in parts} - {*groups}))
    for group in groups:
        of_group = [it for it in parts if it["group"] == group]
        count = len(of_group)
        if not count or {it["part"] for it in of_group} != {f"{number}/{count}" for number in range(1, count + 1)}:
            yield f"the parts of `{group}` are {', '.join(sorted(it['part'] for it in of_group)) or 'not there'}"
            continue
        every = of_group[0]["all"]
        if any(it["all"] != every for it in of_group):
            yield f"the parts of `{group}` divide different tests"
        if group == "variants":  # here each part has the same test, which divides its programs by itself
            shares = [it["variants"] | {"variants": it["part"]} for it in of_group]
            passed = [share for share in shares if is_good(LONG, share)]
            yield from (f"part {share['variants']} of `variants` is {share['status']}" for share in shares if share not in passed)
            # A red share lacks programs, but says nothing of the shards of the others.
            yield from variant_shards.wrong_together(passed, variant_shards.programs() if len(passed) == count else ())
        else:
            times = Counter(label for it in of_group for label in it["once"] + it["refused"] + it["never"])
            yield from (f"{label} is in {times[label]} parts" for label in sorted({*every, *times}) if times[label] != 1)
            yield from (f"{label} is no test of `{group}`" for label in sorted({*times} - {*every}))
        for it in of_group:
            if group == "programs" and it["ordered"].keys() != it["threads"].keys():
                yield f"part {it['part']} of `{group}` repeated other tests with ordered loads"
            for label, times in [*it["threads"].items(), *it["ordered"].items()]:
                if times != (wanted := FEWER.get(label, TIMES)):
                    yield f"{label} ran {times} times, not {wanted}"


def check_all(groups, *files):
    """Compares the parts of a run, and writes how long each test took."""
    parts = [json.loads(Path(file).read_text(encoding="utf-8")) for file in files]
    took = Counter()
    for it in parts:
        if it["group"] != "variants":
            took.update(it["seconds"])
    head = "# By the Rattled project.\n# SPDX-License-Identifier: Apache-2.0\n"
    head += "# ../../aarch64-linux/tests/run.py says what this is for.\n"
    lines = "".join(f"{spent:.0f} {label}\n" for label, spent in sorted(took.items()) if spent >= 5)
    Path("seconds.txt").write_text(head + lines, encoding="utf-8")
    wrong = [*wrong_with(parts, groups.split(","))]
    print("".join(f"error: {it}\n" for it in wrong), end="")
    ran = [len({label for it in parts for label in it[kind]}) for kind in ("once", "threads", "refused")]
    print("{} tests ran, {} of them start threads, and {} can't pass".format(*ran))
    sys.exit(bool(wrong))


def main(group, which_part):
    part, parts = map(int, which_part.split("/"))
    single = group in ("compiler", "diagnostics")
    if single and (not ON_MACOS or which_part != "1/1"):
        sys.exit(f"error: use {group} 1/1 on a Mac")
    if ON_MACOS:
        get_gnu(install=group != "compiler")
    else:
        take("whole")
        take("whole.ordered", "rattle.ordered")  # whole.sh calls it so too
    rules = [json.loads(line)["rule"] for line in query(f"kind('_test rule$', {ALL})", "--output=streamed_jsonproto")]
    rules = {rule["name"]: rule for rule in rules}
    listed, folders = missing()
    never = {label for label in rules if label.startswith(folders) or listed.get(label, "").startswith(NEVER)}
    if lost := {label for label in never if only_here(rules[label])}:
        sys.exit(f"error: no machine would run {min(lost)}, which needs this one, but missing.txt leaves it out")
    rules = {label: rule for label, rule in rules.items() if not label.startswith(folders)}
    if gone := (listed.keys() | FEWER.keys()) - rules.keys():
        sys.exit(f"error: {MISSING.relative_to(RATTLE)} or FEWER names {min(gone)}, which is no test")
    if group in ("programs", "compiler"):
        without_verdicts()
        rules = {label: rule for label, rule in rules.items() if runs_program(rule)}
        if group == "compiler":
            rules = {label: rule for label, rule in rules.items() if label.startswith("//compiler/")}
    elif group == "diagnostics":
        rules = {label: rule for label, rule in rules.items() if rule["ruleClass"] == "_errors_test"}
        # Neither the list of targets above nor missing.txt may leave out a diagnostic.
        if sorted(rules) != sorted(query("kind('^_errors_test rule$', //...)")) or rules.keys() & listed.keys():
            sys.exit("error: the diagnostics on a Mac must include every errors_test")
    else:
        rules = {label: rule for label, rule in rules.items() if in_others(rule)}
        long = rules.pop(LONG)
    options = []
    if single:
        chosen, options = sorted(rules), ["--nocache_test_results"]
    elif group == "variants":
        rules, chosen, options = {LONG: long}, [LONG], [f"--test_env=VARIANTS={which_part}", "--test_output=all"]
    elif SECONDS.exists():
        # The other group proves the library in most of its parts.
        together = prover = frozenset()
        if group == "programs":
            together = rules.keys() & set(query(WITH_PROOFS))
            prover = rules.keys() & set(query(WITH_PROVER, "--noimplicit_deps", "--notool_deps"))
        chosen = sorted(divide(seconds(rules, together, prover), parts, together, prover)[part - 1])
    else:
        weights = {label: WEIGHT[value(rule, "timeout") or "short"] for label, rule in rules.items()}
        chosen = part_of(weights, [], part, parts)
    if not ON_MACOS and any("needs_gdb" in value(rules[label], "tags") for label in chosen):
        get_gdb()

    expected = [label for label in chosen if label not in listed]
    if single and not expected:
        sys.exit(f"error: no tests of {group} would run")
    print(f"== {len(expected)} tests", flush=True)
    proofs = [label for label in expected if rules[label]["ruleClass"] in PROOFS]
    rest = [label for label in expected if label not in proofs]
    if no_disks := WITH_DISKS in rest and not allows_disks():
        options.append("--test_env=WITHOUT_DISKS=1")
    # The slowest program takes 19 minutes without the optimizer.
    options += ["--norun_validations", "--test_timeout=3600,3600,10800,14400"]
    found = test(proofs) | test(rest, *options)

    in_question = [label for label in expected if not ON_MACOS and may_have_threads(rules[label]) and is_good(label, found[label])]
    print(f"== which of {len(in_question)} start a thread", flush=True)
    traced = test(in_question, "--norun_validations", "--test_output=summary", f"--run_under={HERE / 'thread.sh'}")
    # One that only fails under strace may start one too.
    threaded = [label for label in in_question if not is_good(label, traced[label])]
    counts = {label: FEWER.get(label, TIMES) for label in threaded}
    again = {label: count for label, count in counts.items() if count > 1}
    print(f"== {len(again)} tests again, {sum(again.values())} runs", flush=True)
    ran = {"group": group, "part": which_part, "all": sorted(rules), "once": expected}
    ran["threads"] = {label: found[label].get("runs", 0) for label in threaded}
    found |= (repeated := repeat(again, options))
    ran["threads"] |= {label: repeated[label].get("runs", 0) for label in again}
    ran["ordered"] = {}
    if group == "variants":
        ran["variants"] = {key: value for key, value in found[LONG].items() if key in ("status", "shards")}
    if group == "programs" and not ON_MACOS:
        print("== the same with ordered loads", flush=True)
        found |= (repeated := in_order(counts, options, rules))
        ran["ordered"] = {label: repeated[f"{label} with ordered loads"].get("runs", 0) for label in counts}

    bad = [label for label in chosen if label in listed and not listed[label].startswith(NEVER)]
    print(f"== {len(bad)} tests that can't pass", flush=True)
    refused = test(bad, "--norun_validations", *(["--nocache_test_results"] if group == "compiler" else []))
    verified = []
    for label in bad:
        if wrong := why_not(label, listed[label], refused):
            found[label] = refused[label] | {"status": wrong}
        else:
            verified.append(label)

    Path(f"results-{group}-{part}.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    ran |= {"refused": verified, "never": sorted(never.intersection(chosen)), "seconds": SPENT}
    Path(f"ran-{group}-{part}.json").write_text(json.dumps(ran, indent=1), encoding="utf-8")
    if single:
        trouble = [*wrong_with([ran], [group])]
        for label in expected:
            result = found.get(label, {})
            runs = result.get("runs")
            if result.get("status") != "PASSED" or type(runs) is not int or runs < 1:
                trouble.append(f"{label} has no passing run")
        if trouble:
            sys.exit("\n".join(trouble))
    lines = report(found)
    if ON_MACOS:
        lines.append("Each ran once")
    else:
        lines.append(f"{len(threaded)} of them start threads. They ran {sum(counts.values())} times, up to {TIMES} times each")
    if group == "programs" and not ON_MACOS:
        lines.append("They ran as often with ordered loads")
    lines += [f"{label} ran {counts[label]} times, since it is slow" for label in threaded if label in FEWER]
    if no_disks:
        lines.append(f"{WITH_DISKS} left out its small disks, since this machine lets nobody make one")
    lines.append(f"{len(verified)} others can't pass, as missing.txt says")
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"## {group} {which_part}\n" + "\n".join(lines) + "\n")
    sys.exit(lines[0].startswith("FAIL"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--all"]:
        check_all(*sys.argv[2:])
    main(*sys.argv[1:])
