#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: `--pool ²` is called incorrectly, and no crash. `--share` runs a part of the programs,
# with about as many seconds as any other, and `needs` names the programs for it. `--times` keeps the time of each build and test.

"""Runs the workspace's test programs side by side instead of one after another.

'cargo test' builds every test program and then runs them in a row. When the workspace had 245, the
241 of them that print their time took 46 minutes so, on a machine whose 76 processors stood mostly idle. All 245,
sixteen at a time, took nine and a half.

    par_tests.py build LIST [--skip PACKAGE:TARGET]... [--times FILE] -- SCOPE...
                                                                         build the programs, write what to run to LIST
    par_tests.py run LIST [--pool N] [--ignored FILE | --without FILE] [--share K/N] [--account FILE [--attest SHA256]] [--times FILE]
                                                                         run them, at most --pool at a time
    par_tests.py needs LIST --share K/N [--ignored FILE]                 names the programs that a machine needs to run that share
    par_tests.py account N FILE...                                       say whether the N shares ran everything once
    par_tests.py --cases                                                 test this tool on stand-ins; builds nothing

SCOPE is what 'cargo test' takes to say which packages: --workspace, or -p NAME.

They are two commands so that devloop.sh can build in the foreground, where a build that fails stops it at once,
and then let the programs run in the background while it goes on with its other steps.

As under cargo: each program runs in its package's folder, with CARGO_MANIFEST_DIR set to it, and its output
follows a line '     Running PATH (PROGRAM)'. Cargo's other variables (CARGO, CARGO_PKG_NAME and so on) are not set:
no test of this workspace reads one when it runs; what env!() reads was fixed when the program was built.
A failed program is told in cargo's words too: 'error: test failed, to rerun pass ...'.
Otherwise than under cargo: every program runs, also after one has failed, and the failed ones are named
together at the end. A program's output is printed when it ends, so the order differs from run to run. The
programs named in slow-first.txt, beside this file, start first, the longest before the others. That list only orders the work.
If it is out of date the run takes longer and says so; nothing is skipped.
They start while the threads that slow-first.txt and long-tests.txt give them are together no more than twice the machine's processors.
Unless told, at most 16 run at a time, or half as many as the machine has GiB of free memory.
An assertion that bounds a time or needs free memory may say '[needs a calm machine]' in its message. If a program fails in
such assertions alone, those tests run once more after all programs have ended, one at a time, and that run decides. Its log has to
name just those tests. The first run has to have come to the end of Rust's harness, and its own log has to name the same failed tests
as its last words do: they could else be those of another program that a test ran, and what failed here would never run again.
Not run here: doc-tests, which are not programs. 'cargo test --doc' runs those.

--skip leaves out one test target (a file under PACKAGE's tests/). One that names no such target is an error:
it would otherwise skip nothing and look as if it had.

--ignored also runs single tests that are marked #[ignore], in a second start of their program. FILE holds, under
a line '[PACKAGE:TARGET]' or '[PACKAGE:LIBRARY (unit tests)]', the whole names of that program's tests, one a line.
A line that starts with '#' is a comment. The program is asked for its ignored tests first. A name that it does not
list is an error: it would otherwise run nothing and look as if it had passed. So is a program that is not in LIST,
and a program with no name under it. FILE has to name just the tests whose #[ignore] says that devloop.sh runs them (LONG below):
one of them that it leaves out would run nowhere, and one with another reason may do nothing unless somebody asks for it.
--without checks FILE in the same way and runs none of its tests, so that a run without them still finds a stale name.

A program that long-tests.txt names is run in pieces: each test that stands there by itself, and the others in a few piles, all by
their names. What to run is what the program lists when asked. Afterward its own log has to name the same tests, each once.
So a test that is new, or that gets another name, runs too, and one that was left out fails the run. So does one that failed by this
log, whatever status the program ends with.
A program that runs whole has to come to the end of Rust's harness: its last words count the tests that its log names, and with the
ignored ones they are all that it said it has at first. One that a test ends early with status 0 would else pass for all of them.
If a test runs another such program, that one has to come to its end too.

--share 1/2 runs one of two halves of the programs and of those pieces, and 2/2 the other. So two machines that were given the same
programs run each test once. Each start goes to the share with the least to do until then (starts.py beside this tool). With
--account the run also writes what it was given into FILE. `account` takes the files of all shares and fails unless each program
and each test of those in pieces was given to just one. It is told how many shares there have to be: the files could all be wrong.
With --attest SHA256 the account includes the actual completions from the programs with this digest. Only then can
ANTT_TEST_MACHINES give the processors in share order, to move pieces of the programs included in every archive.
histories.py checks the division against every share and the completions against the independent list from the builder.

--times adds lines to FILE, as times.py beside this tool describes them: how long each crate took to compile, each program to
run and each single test. Without it nothing is measured. A program with 'harness = false' tells of its parts only if it runs in pieces.

Exit status: 0, every program passed, at once or in that second run. 1, at least one failed. 2, nothing can be said: wrong usage, the build
failed, a --skip or a line of FILE names nothing, or there is no program to run.
"""

import concurrent.futures
import contextlib
import functools
import itertools
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True  # nothing is written into the tree that holds this tool
import histories  # noqa: E402
import starts  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
CALM = "[needs a calm machine]"
LONG = "a minute or more: devloop.sh runs it without --landing"  # devloop.sh counts these marks in the sources as well
PLACES = 2  # for each processor. A program takes as many as it has threads


def stop(words):
    print("par_tests.py: " + words, file=sys.stderr)
    sys.exit(2)


def note(file, *fields):
    """One more line for times.py. A single write, since devloop.sh's lanes add theirs meanwhile."""
    if file:
        with open(file, "a", encoding="utf-8") as out:
            out.write("\t".join(str(f) for f in fields) + "\n")


def note_units(file, report):
    """What cargo's own report of a build says of each crate, for people alone: if cargo writes it otherwise some day, the build still counts."""
    try:
        text = pathlib.Path(report).read_text(encoding="utf-8")
        units = json.loads(re.search(r"(?s)const UNIT_DATA = (\[.*?\n\]);", text)[1])
        rows = [
            (u["start"], u["duration"], "%s%s" % (u["name"], u["target"]))
            for u in units
        ]
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("   the build's times are not known: %s cannot be read: %r" % (report, e))
        return
    for row in rows:
        note(file, "unit", *row)


def without_harness(manifest):
    """The targets of a package that are programs of their own, and know none of the options of Rust's test programs."""
    import tomllib  # only a build needs it, and an old Python has none

    told = tomllib.loads(pathlib.Path(manifest).read_text(encoding="utf-8"))
    targets = [t for kind in ("test", "bin") for t in told.get(kind, [])]
    return {t["name"] for t in targets if t.get("harness") is False}


def choose(artifacts, names, skips, bare=lambda manifest: ()):
    """The programs to run, from cargo's JSON messages, and the skips that met none. 'names' maps a manifest's path to its package's name,
    and 'bare' to its targets without a harness."""
    programs, met = [], set()
    for m in artifacts:
        if (
            m.get("reason") != "compiler-artifact"
            or not m.get("executable")
            or not m.get("profile", {}).get("test")
        ):
            continue
        folder = os.path.dirname(m["manifest_path"])
        package, target = names[m["manifest_path"]], m["target"]
        is_test = "test" in target["kind"]
        key = package + ":" + target["name"]
        if is_test and key in skips:
            met.add(key)
            continue
        shown = os.path.relpath(target["src_path"], folder)
        programs.append(
            {
                "name": key if is_test else key + " (unit tests)",
                "shown": shown if is_test else "unittests " + shown,
                "rerun": "-p %s %s"
                % (
                    package,
                    "--test " + target["name"]
                    if is_test
                    else "--bin " + target["name"]
                    if "bin" in target["kind"]
                    else "--lib",
                ),
                "program": m["executable"],
                "folder": folder,
                "harness": target["name"] not in bare(m["manifest_path"]),
            }
        )
    unmet = sorted(set(skips) - met)
    return programs, unmet


def build(argv):
    usage = "usage: par_tests.py build LIST [--skip PACKAGE:TARGET]... [--times FILE] -- SCOPE..."
    if "--" not in argv or not argv or argv[0].startswith("-"):
        stop(usage)
    cut = argv.index("--")
    out, options, scope = argv[0], argv[1:cut], argv[cut + 1 :]
    if len(options) % 2 or set(options[::2]) - {"--skip", "--times"} or not scope:
        stop(usage)
    pairs = list(zip(options[::2], options[1::2], strict=True))
    skips = [value for option, value in pairs if option == "--skip"]
    times = dict(pairs).get("--times")
    meta = subprocess.run(
        ["cargo", "metadata", "--no-deps", "--format-version", "1"],
        stdout=subprocess.PIPE,
        text=True,
    )
    if meta.returncode != 0:
        stop("'cargo metadata' failed")
    meta = json.loads(meta.stdout)
    names = {p["manifest_path"]: p["name"] for p in meta["packages"]}
    # (the compiler's own messages go to the terminal as always; only the list of what was built is read)
    made = subprocess.run(
        [
            "cargo",
            "test",
            *scope,
            "--no-run",
            "--message-format=json-render-diagnostics",
            *(["--timings"] if times else []),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    if made.returncode != 0:
        stop("the test programs did not build: cargo's messages are above")
    if times:
        note_units(times, meta["target_directory"] + "/cargo-timings/cargo-timing.html")
    programs, unmet = choose(
        [json.loads(l) for l in made.stdout.splitlines() if l.startswith("{")],
        names,
        skips,
        functools.cache(without_harness),
    )
    if unmet:
        stop(
            "--skip names no test target that was built (renamed or removed?): "
            + " ".join(unmet)
            + ". In devloop.sh these come from the list LANDING_SKIP at its top: correct it there."
        )
    if not programs:
        stop("cargo built no test program for: " + " ".join(scope))
    pathlib.Path(out).write_text(json.dumps(programs, indent=1))
    print(
        "   %d test programs built%s"
        % (len(programs), ", without " + " ".join(skips) if skips else "")
    )


def slow_first():
    """The name of each program in the file, with its processor seconds and how many processors it can keep busy."""
    return [
        (name, (seconds, threads))
        for seconds, threads, name in starts.table(HERE / "slow-first.txt", 3)[""]
    ]


def processors():
    ours = getattr(os, "sched_getaffinity", None)
    return len(ours(0)) if ours else os.sysconf("SC_NPROCESSORS_ONLN")


def pool_that_fits():
    """How many programs may run at a time: each can take some 2 GiB."""

    def read(file, pattern):
        try:
            return int(re.search(pattern, pathlib.Path(file).read_text())[1])
        except (OSError, TypeError):
            return None

    free = read("/proc/meminfo", r"MemAvailable: +(\d+)")
    # (a Mac has no such file, and here only says how much it has in all)
    free = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") if free is None else free << 10
    # (a container may have less than the machine)
    limit = read("/sys/fs/cgroup/memory.max", r"(\d+)")
    if limit:
        free = min(
            free, limit - (read("/sys/fs/cgroup/memory.stat", r"anon (\d+)") or 0)
        )
    return max(1, min(16, free >> 31))


def second_run(p, status, said, ran):
    """The program with the arguments that run its failed tests again, if all of them need a calm machine. Its harness has to have come
    to its end, and to tell of just the tests that its own log says have failed. They could be those of a program that a test ran."""
    told = dict(re.findall(r"(?ms)^---- (\S+) stdout ----$(.*?)(?=^---- |\Z)", said))
    failed = [name for how, name, _ in ran if how != "ok"]
    if status != 101 or not told or sorted(told) != sorted(failed):
        return None
    if any(CALM not in words for words in told.values()):
        return None
    how, has, passed, counted, *others = ended(said) or [""] * 4
    if (how, passed, counted) != ("FAILED", len(ran) - len(failed), len(failed)) or has != sum((passed, counted, *others)):
        return None
    arguments = ["--include-ignored", "--test-threads=1", "--exact", *told]
    return dict(
        p,
        arguments=arguments,
        shown=p["shown"] + ", again",
        again=list(told),
        tests=list(told),
    )


def told_of(log):
    """How each test ended that a program's own log names as run, a benchmark too, with its name and its seconds. That is `ok`, or words
    that begin with `failed`. Without --times there are no seconds."""
    try:
        text = pathlib.Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return re.findall(r"(?m)^(ok|failed\b.*?) (\S+)(?: <([\d.]+)s>)?$", text)


def ended(said):
    """What a program's own harness, if that is Rust's, says at its end: `ok` or `FAILED`, how many tests it has, and how many of them passed,
    failed, are ignored and were measured. It is None if it came to no end. A test can run another such program, whose words then stand
    between this one's first and last. So each that begins has to end, and only the last end is this one's."""
    told = re.findall(r"(?m)^(?:running (\d+) tests?$|test result: (.*))", said)
    still_run = list(itertools.accumulate(1 if has else -1 for has, _ in told))
    last = re.match(r"(ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured; ", told[-1][1] if told else "")
    if not last or 0 not in still_run[-1:] or 0 in still_run[:-1]:
        return None
    how, *counts = last.groups()
    return [how, int(told[0][0]), *map(int, counts)]


def cut_short(said, ran):
    """What to say if a program with Rust's harness ended with status 0 before its harness did, or not as its own log says."""
    how, has, passed, failed, ignored, measured = ended(said) or [""] * 6
    if (how, failed) != ("ok", 0):
        return "par_tests.py: it ended with status 0, and never said that its tests had ended.\n"
    if passed != len(ran) or passed + ignored + measured != has:
        return (
            "par_tests.py: it says that %d test(s) passed and %d are ignored, of %d, and its own log names %d.\n"
            % (passed, ignored, has, len(ran))
        )
    return ""


def other_tests(asked, ran):
    """What to say if a program didn't run just the tests that it was asked for, each once."""
    if sorted(asked) == sorted(ran):
        return ""
    words = [
        "par_tests.py: it was asked for %d test(s), and its own log names %d."
        % (len(asked), len(ran))
    ]
    for what, names in (
        ("Not run", set(asked) - set(ran)),
        ("Not asked for", set(ran) - set(asked)),
        ("Run twice", {name for name in set(ran) if ran.count(name) > 1}),
    ):
        if names:
            words.append("%s: %s" % (what, " ".join(sorted(names)[:20])))
    return "\n".join(words) + "\n"


def run_one(p, times=None):
    env = dict(os.environ, CARGO_MANIFEST_DIR=p["folder"])
    command, log, ran = [p["program"], *p.get("arguments", [])], None, []
    records = None
    if "id" in p and set(p.get("tests", ())) & histories.PIECES:
        if len(p["tests"]) != 1:
            raise ValueError("each history test must have its own start")
        records = tempfile.NamedTemporaryFile(prefix="par-histories-")
        env["ANTT_HISTORY_LOG"] = records.name
    if p.get("tests") or p.get("harness"):
        # (what a test's threads and children print can stand in the middle of the program's own lines, but not in this file)
        log = tempfile.NamedTemporaryFile(prefix="par-tests-")
        command += ["--logfile", log.name]
    if times and p.get("harness"):
        command += ["-Zunstable-options", "--report-time"]
    start = time.monotonic()
    try:
        child = subprocess.Popen(
            command,
            cwd=p["folder"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except OSError as e:
        return p, 127, "it could not be started: %s\n" % e, 0.0, []
    with child:
        said = child.stdout.read().decode("utf8", "replace")
        # (as wait does, but it also gives the processor seconds, with those of all that the program started and waited for)
        _, status, used = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    took = time.monotonic() - start
    note(times, "program", round(took, 2), round(used.ru_utime + used.ru_stime, 2), p["name"])
    status = child.returncode
    if records:
        with records:
            p["records"] = [json.loads(line) for line in records]
    if log:
        ran = told_of(log.name)
        log.close()
        for _, name, seconds in ran:
            if times and seconds:
                note(times, "test", seconds, p.get("of", p["name"]), name)
        failed, wrong = [name for how, name, _ in ran if how != "ok"], ""
        # (101 is what Rust's harness ends with if a test failed. Those may run again, and nobody would then look for one left out.)
        if failed and status == 0:
            wrong = "par_tests.py: it ended with status 0, and its own log says that these failed: %s\n" % " ".join(failed)
        elif p.get("tests") and status in (0, 101):
            wrong = other_tests(p["tests"], [name for _, name, _ in ran])
        # A piece (also a calm retry) owes both its exact names and the end of its own
        # harness. Even a full log can precede an early exit or a child's last line.
        if not wrong and p.get("harness") and status == 0:
            wrong = cut_short(said, ran)
        said, status = said + wrong, 1 if wrong else status
    if "id" in p and status in (0, 101):
        # (what its harness said at its end is compared above and in second_run)
        if log:
            p["ran"] = [name for _, name, _ in ran]
        elif re.fullmatch(histories.BARE[p["name"]], said.rstrip().split("\n")[-1]):
            p["ran"] = [p["name"]]
        else:
            said, status = said + "missing final line of program\n", 1
    return p, status, said, took, ran


def side_by_side(given, places, most, work):
    """Yields what `work` says of each start, as they end. They begin in their order, each once so many places are free as it has threads,
    and never more than `most` at a time."""
    waiting, running, free = list(given), {}, places
    with concurrent.futures.ThreadPoolExecutor(places) as workers:
        while waiting or running:
            while waiting and len(running) < most and min(waiting[0]["threads"], places) <= free:
                p = waiting.pop(0)
                takes = min(p["threads"], places)
                free -= takes
                running[workers.submit(work, p)] = takes
            # (with nothing running all places are free, and the next start fits. Were that wrong, this would go round for ever.)
            if not running:
                raise RuntimeError("%d of %d places are free, and nothing runs" % (free, places))
            ended, _ = concurrent.futures.wait(
                running, return_when=concurrent.futures.FIRST_COMPLETED
            )
            for job in ended:
                free += running.pop(job)
                yield job.result()


def sections(path):
    """The tests that the file names under each line '[PROGRAM]'."""
    found, tests = {}, None
    try:
        lines = pathlib.Path(path).read_text().splitlines()
    except OSError as e:
        stop("%s cannot be read: %s" % (path, e))
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            tests = found.setdefault(line[1:-1], [])
        elif tests is None:
            stop("%s:%d: a test's name stands before any line '[PROGRAM]'" % (path, n))
        else:
            tests.append(line)
    return found


def asked_for(p, *options):
    """What the program prints with --list and these options."""
    try:
        asked = subprocess.run(
            [p["program"], "--list", *options],
            cwd=p["folder"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            text=True,
        )
    except OSError as e:
        stop("%s could not be asked for its tests: %s" % (p["name"], e))
    if asked.returncode != 0:
        stop(
            "'%s' ended with status %d when asked for its tests with --list; its messages are above"
            % (p["name"], asked.returncode)
        )
    return asked.stdout.splitlines()


def listed_by(p, *more):
    """The names of the tests that the program lists. A benchmark is one too: here it runs once, as a test."""
    lines = asked_for(p, *more, "--format", "terse")
    return {l.rpartition(": ")[0] for l in lines if l.endswith((": test", ": benchmark"))}


def reasons_of(p):
    """Why each ignored test is, in the words of its #[ignore]. Only this form of the list has them."""
    lines = asked_for(p, "--ignored", "--format", "json", "-Zunstable-options")
    told = [json.loads(l) for l in lines if l.startswith("{")]
    return {
        t["name"]: t.get("ignore_message") or ""
        for t in told
        if t.get("event") == "discovered" and t.get("type") in ("test", "benchmark")
    }


def ignored_tests(programs, path):
    """A second start of each program that the file names, with the arguments that run those tests alone."""
    by_name, second = {p["name"]: p for p in programs}, []
    for name, tests in sections(path).items():
        p = by_name.get(name)
        if p is None:
            stop(
                "%s names the program '%s', which is not among those to run (renamed or removed?)"
                % (path, name)
            )
        if not tests:
            # (given no name, the program would run every ignored test it has)
            stop("%s names no test under '[%s]'" % (path, name))
        has = reasons_of(p)
        gone = [t for t in tests if t not in has]
        if gone:
            stop(
                "%s names tests that '%s' does not list as ignored (renamed, removed, or without #[ignore]?): %s"
                % (path, name, " ".join(gone))
            )
        long = {t for t, reason in has.items() if reason == LONG}
        for what, those in (
            ("names twice", {t for t in tests if tests.count(t) > 1}),
            ("names, though they are ignored for another reason,", set(tests) - long),
            ("does not name, so that no gate would run them,", long - set(tests)),
        ):
            if those:
                stop("%s %s these tests of '%s': %s" % (path, what, name, " ".join(sorted(those))))
        # (With --exact a name is matched whole, so it cannot also match a longer name that contains this one.)
        arguments = ["--ignored", "--exact", *tests]
        second.append(
            dict(
                p,
                name=name + " --ignored",
                shown=p["shown"] + " --ignored",
                tests=tests,
                arguments=arguments,
                rerun=" ".join([p["rerun"], "--", *arguments]),
            )
        )
    return second


def tests_of_the_cut(programs, longest, ignored):
    """For each program that long-tests.txt names, the tests to run: all but the ignored ones, and of those the ones in `ignored`."""
    wanted = {}
    for p in programs:
        if p["name"] not in longest:
            continue
        # (a program without Rust's harness is cut too, if it knows the options that list its parts and run them by name)
        everything = listed_by(p)
        if not everything:
            stop(
                "tools/par-tests/long-tests.txt names '%s', which lists no test"
                % p["name"]
            )
        wanted[p["name"]] = (everything - listed_by(p, "--ignored")) | set(
            ignored.get(p["name"], ())
        )
        # (a program without Rust's harness may list the same with --ignored as without. It would never start, and its account be right.)
        if not wanted[p["name"]]:
            stop(
                "'%s' lists all of its tests as ignored, and none of them is to run. Does it know the option --ignored?"
                % p["name"]
            )
        gone = [t for *_, t in longest[p["name"]] if t not in everything]
        if gone:
            print(
                "   tools/par-tests/long-tests.txt is out of date, which costs time and nothing else. '%s' lists no %s"
                % (p["name"], " ".join(gone))
            )
    return wanted


def division(programs, names_tests, ignored_too, parts, machines="fixed"):
    """Every start of the whole run, those of each share, the tests to run of each program that is cut, and the ignored tests named."""
    ignored = ignored_tests(programs, names_tests) if names_tests else []
    seconds, longest = (
        dict(slow_first()),
        starts.table(HERE / "long-tests.txt", 3),
    )
    named = {p["name"][: -len(" --ignored")]: p["tests"] for p in ignored}
    wanted = tests_of_the_cut(programs, longest, named if ignored_too else {})
    if ignored_too:
        programs = programs + [
            p for p in ignored if p["name"][: -len(" --ignored")] not in wanted
        ]
    everything = starts.of_all(
        programs, seconds, longest, wanted, parts, processors()
    )
    # The table prices the default 16-worker oracle. On the ordinary Linux machines each
    # fixture piece now keeps only one processor busy. Start it early, with room for other tests.
    # Only the order within a share depends on threads. The builder need not set this variable.
    if os.environ.get("ANTT_ORACLE_THREADS") == str(histories.WORKERS):
        for start in everything:
            if start.get("of") == "antt:incremental_oracle" and len(start["tests"]) == 1:
                test = start["tests"][0]
                if test in histories.PIECES:
                    parts_of_test = histories.PARTS[test.rsplit("_", 1)[0]]
                    start["threads"] = min(start["threads"], histories.WORKERS // parts_of_test)
    return everything, starts.divided(everything, parts, machines), wanted, ignored


def list_of(path):
    try:
        programs = json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError) as e:
        stop("%s cannot be read: %s" % (path, e))
    if not programs:
        stop(path + " names no program")
    return programs


def share_of(words):
    share = re.fullmatch(r"([1-9])/([1-9])", words)
    return (int(share[1]), int(share[2])) if share and share[1] <= share[2] else None


def needs(argv):
    """The programs that `run` with the same share starts, and those that it asks for their tests to divide them."""
    usage = "usage: par_tests.py needs LIST --share K/N [--ignored FILE]"
    options = dict(zip(argv[1::2], argv[2::2]))
    share = share_of(options.get("--share", ""))
    if len(argv) % 2 == 0 or len(argv) != 1 + 2 * len(options) or set(options) - {"--share", "--ignored"} or not share:
        stop(usage)
    programs, names_tests = list_of(argv[0]), options.get("--ignored")
    with contextlib.redirect_stdout(sys.stderr):  # what it says of an old list is no path
        _, shares, wanted, ignored = division(programs, names_tests, bool(names_tests), share[1])
    asked = {*wanted, *(p["name"][: -len(" --ignored")] for p in ignored)}
    needed = {p["program"] for p in shares[share[0] - 1]}
    needed |= {p["program"] for p in programs if p["name"] in asked}
    print("\n".join(sorted(needed)))


def add_up(parts, *files):
    """Whether so many shares, whose accounts these are, ran each program and test once."""
    try:
        accounts = [json.loads(pathlib.Path(f).read_text()) for f in files]
    except (OSError, ValueError) as e:
        stop("an account cannot be read: %s" % e)
    wrong = starts.missing(accounts, int(parts))
    for what in wrong:
        print("error: " + what)
    if not wrong:
        for name, (count, _) in accounts[0]["all"].items():
            print(
                "   %d %s, each in just one of %d shares"
                % (
                    count,
                    "tests of " + name if name else "whole programs",
                    len(accounts),
                )
            )
    sys.exit(1 if wrong else 0)


def run(argv):
    usage = "usage: par_tests.py run LIST [--pool N] [--ignored FILE | --without FILE] [--share K/N] [--account FILE [--attest SHA256]] [--times FILE]"
    if not argv or len(argv) % 2 == 0:
        stop(usage)
    options = dict(zip(argv[1::2], argv[2::2], strict=False))
    if (
        set(options)
        - {"--pool", "--ignored", "--without", "--share", "--account", "--times", "--attest"}
        or {"--ignored", "--without"} <= set(options)
        or len(options) != len(argv) // 2
    ):
        stop(usage)
    if (
        not options.get("--pool", "16").isdecimal()
        or int(options.get("--pool", "16")) < 1
    ):
        stop(usage)
    share = share_of(options.get("--share", "1/1"))
    if not share:
        stop(usage)
    pool, times = int(options.get("--pool") or pool_that_fits()), options.get("--times")
    if "--account" in options:
        pathlib.Path(options["--account"]).unlink(missing_ok=True)
    if "--attest" in options and ("--account" not in options or not re.fullmatch("[a-f0-9]{64}", options["--attest"])):
        stop(usage)
    names_tests = options.get("--ignored") or options.get("--without")
    part, parts = share
    programs = list_of(argv[0])
    machines = "fixed"
    if "--attest" in options:
        machines = os.environ.get("ANTT_TEST_MACHINES", "fixed")
        for p in programs:
            p["id"] = histories.program_id(p)
    everything, shares, wanted, ignored = division(
        programs, names_tests, "--ignored" in options, parts, machines
    )
    ordered = shares[part - 1]
    # (`account` holds the shares together that the machines were given. This holds the division itself, on each.)
    plans = [starts.account(everything, s, wanted, k, parts) for k, s in enumerate(shares, 1)]
    wrong = starts.missing(plans, parts)
    if wrong:
        stop("the tests were not divided well: " + "; ".join(wrong))
    if not ordered:
        stop("there is no program for this share")
    if "--attest" in options:
        plan = histories.division(machines, plans)
        print("Division before the first test:", plan, flush=True)
        note(times, "division", json.dumps(plan), json.dumps(plans[part - 1]["here"]))
    began, failed, took, again, passed = time.monotonic(), [], {}, [], []

    def tell(p, status, said, ran):
        print("     Running %s (%s)" % (p["shown"], p["program"]))
        print(said, end="" if said.endswith("\n") else "\n")
        second = None if "again" in p else second_run(p, status, said, ran)
        if second:
            again.append(second)
            print("   (these tests need a calm machine, and run again at the end)")
        elif status != 0:
            failed.append(p["name"])
            # (cargo's own words, which people know and scripts look for)
            print("error: test failed, to rerun pass `%s`" % p["rerun"])
            print(
                "   (it ended with status %d; a negative number is a signal)" % status
            )
        sys.stdout.flush()

    completed = []
    for p, status, said, its_seconds, ran in side_by_side(
        ordered, PLACES * processors(), pool, lambda p: run_one(p, times)
    ):
        completed.append(p)
        took[p["name"]] = round(its_seconds, 1)
        tell(p, status, said, ran)
    for p in again:
        # (its log has to name just these tests: one that the program does not know would run nothing)
        _, status, said, _, ran = run_one(p, times)
        tell(p, status, said, ran)
        passed += p["again"] * (status == 0)
    wall = time.monotonic() - began
    slowest = sorted(took.items(), key=lambda x: -x[1])
    print(
        "   %d test programs, at most %d at a time: %.0f s by the clock; their own times add up to %.0f s"
        % (len(ordered), pool, wall, sum(took.values()))
    )
    print("   the longest: " + "; ".join("%s %.0f s" % x for x in slowest[:5]))
    if names_tests:
        print(
            "   %s the %d ignored test(s) that %s names"
            % (
                "with" if "--ignored" in options else "without",
                sum(len(p["tests"]) for p in ignored),
                names_tests,
            )
        )
    # (only a program that takes a good part of the whole run gains by an early start)
    given = {p["name"] for p in ordered if p["seconds"] != starts.UNKNOWN}
    late = [n for n, s in slowest if s > 60 and s > wall / 3 and n not in given]
    if late:
        print(
            "   tools/par-tests/slow-first.txt is out of date, which cost time and nothing else. These took over a third of the run and are not in it: "
            + " ".join(late)
        )
    if passed:
        print("   failed beside the others, and passed alone: " + " ".join(passed))
    if failed:
        print(
            "TEST PROGRAMS FAILED (%d of %d): %s"
            % (len(failed), len(ordered), " ".join(sorted(failed)))
        )
        print(
            "Each one's output stands above, after its line 'Running', and ends with a line 'error: test failed' that says what to give 'cargo test' to run it again."
        )
        sys.exit(1)
    if "--account" in options:
        # Only after every exit and any required calm retry. The retry has already had to
        # run exactly the failed names, successfully. It is not a second assignment.
        told = plans[part - 1]
        if starts.account(everything, completed, wanted, part, parts) != told:
            stop("the completed starts differ from this share's original assignment")
        if "--attest" in options:
            told["division"] = plan
            told.update(histories.evidence(completed, options["--attest"]))
        pathlib.Path(options["--account"]).write_text(json.dumps(told))


def cases():
    """Stand-ins for test programs: shell scripts."""
    wrong = []

    def expect(what, ok):
        if not ok:
            wrong.append(what)

    with tempfile.TemporaryDirectory() as d:

        def stand_in(name, body):
            f = pathlib.Path(d) / name
            # (`reasons TYPE NAME REASON...` lists ignored tests as Rust's harness does with --format json)
            reasons = '{ "type": "%s", "event": "discovered", "name": "%s", "ignore_message": "%s" }\\n'
            f.write_text("#!/bin/sh\nreasons() { printf '%s' \"$@\"; }\n%s\n" % (reasons, body))
            f.chmod(0o755)
            return {
                "name": "p:" + name,
                "shown": "tests/%s.rs" % name,
                "program": str(f),
                "folder": d,
                "rerun": "-p p --test " + name,
            }

        # (each takes a second or two: one that hangs fails here, and not at the limit of a whole job)
        def outcome(programs, *more, limit=120):
            lst = pathlib.Path(d) / "list.json"
            lst.write_text(json.dumps(programs))
            with subprocess.Popen(
                [sys.executable, __file__, "run", str(lst), *more],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            ) as r:
                try:
                    said, _ = r.communicate(timeout=limit)
                except BaseException:
                    # (the programs that it started are in its group, and would run on without it)
                    os.killpg(r.pid, signal.SIGKILL)
                    raise
            return r.returncode, said

        ok = stand_in("ok", 'echo "in $(pwd) at $CARGO_MANIFEST_DIR"')
        bad = stand_in("bad", "echo broken; exit 101")
        killed = stand_in("killed", "kill -9 $$")
        after = stand_in("after", "sleep 0.3; echo ran-after-the-failure")
        s, o = outcome([ok])
        expect("one passing program: status 0", s == 0)
        proof = pathlib.Path(d) / "completed"
        evidence = ("--attest", "a" * 64, "--account", str(proof))
        done = stand_in("done", 'echo "ok m::a" > "$2"; echo "running 1 test"; echo "test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out"')
        s, _ = outcome([dict(done, harness=True)], *evidence)
        expect("what the harness completed", s == 0 and json.loads(proof.read_text())["ran"] == [[histories.program_id(done), ["m::a"]]])
        early = stand_in("early", 'echo "ok m::a" > "$2"; exit 0')
        s, _ = outcome([dict(early, harness=True)], *evidence)
        expect("a successful early exit leaves no old account", s != 0 and not proof.exists())
        s, _ = outcome([dict(ok, name="antt-process-sys:copies", harness=False)], *evidence)
        expect("a bare program has to finish too", s != 0 and not proof.exists())
        for retry in ("m::a", "m::b"):
            busy = stand_in(
                "then-calm",
                'if [ "$1" = --logfile ]; then echo "failed m::a <1.500s>" > "$2"; '
                f'echo "running 1 test"; echo "---- {retry} stdout ----"; echo "{CALM}"; '
                'echo "test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out"; exit 101; fi; '
                'echo "ok $4" > "$6"; echo "running 1 test"; echo "test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out"',
            )
            s, _ = outcome([dict(busy, harness=True)], *evidence)
            expect("only the failed test can be retried", (s == 0) == (retry == "m::a"))
            if retry == "m::a":
                expect("one assignment after the retry", json.loads(proof.read_text())["ran"] == [[histories.program_id(busy), ["m::a"]]])
        its_id = pathlib.Path(d) / "id"
        hangs = stand_in("hangs", 'echo $$ > "%s"; exec sleep 300' % its_id)
        for limit in (2, 10, 50):  # (a busy machine may not have started it after two seconds)
            try:
                outcome([hangs], limit=limit)
            except subprocess.TimeoutExpired:
                if its_id.exists() and its_id.read_text().strip():
                    break
        gone = None
        for _ in range(100):  # (the system takes a moment to clear it away)
            try:
                os.kill(int(its_id.read_text()), 0)
                time.sleep(0.1)
            except ProcessLookupError:
                gone = True
                break
        expect("a program that hangs here ends with its runner", gone)
        times = pathlib.Path(d) / "times.tsv"
        logs = stand_in(
            "logs",
            'echo "given: $*"; while [ "$1" ] && [ "$1" != --logfile ]; do shift; done; '
            '[ ! "$1" ] || printf "ok m::a <1.5s>\\nignored m::b\\n" > "$2"; '
            'echo "running 2 tests"; echo "test result: ok. 1 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out"',
        )
        s, o = outcome([dict(logs, harness=True), ok], "--times", str(times))
        kept = [line.split("\t") for line in times.read_text().splitlines()]
        expect(
            "--times keeps each program's seconds, and those of each test that ran",
            s == 0
            and sorted(k[-1] for k in kept if k[0] == "program") == ["p:logs", "p:ok"]
            and all(float(n) >= 0 for k in kept for n in k[1:-2])
            and [k for k in kept if k[0] == "test"] == [["test", "1.5", "p:logs", "m::a"]],
        )
        expect(
            "a program without a harness gets no option of Rust's, and without --times none is asked for its times",
            re.search(r"given: --logfile \S+ -Zunstable-options --report-time\n", o)
            and "given: \n" in outcome([dict(logs, harness=False)], "--times", str(times))[1]
            and re.search(r"given: --logfile \S+\n", outcome([dict(logs, harness=True)])[1]),
        )
        log = pathlib.Path(d) / "log"
        log.write_text("ok a <1.5s>\nfailed b <0.250s>\nfailed: not so c <2s>\nfailed (time limit exceeded) d\nignored: e f\nok g\n")
        expect(
            "the log of a failed test names the test and says that it failed, with its seconds or without",
            told_of(log)
            == [
                ("ok", "a", "1.5"),
                ("failed", "b", "0.250"),
                ("failed: not so", "c", "2"),
                ("failed (time limit exceeded)", "d", ""),
                ("ok", "g", ""),
            ],
        )
        # A program that runs whole, as Rust's harness ends it, and as it ends if a test ends the program.
        says = 'while [ "$1" != --logfile ]; do shift; done; echo "ok a" > "$2"; echo "ignored b" >> "$2"; '
        begin, end = 'echo "running %d tests"; ', 'echo "test result: ok. %d passed; 0 failed; %d ignored; 0 measured; 0 filtered out"; '
        for what, told, right in (
            ("comes to its end", begin % 2 + end % (1, 1), True),
            ("runs another to its end meanwhile", begin % 2 + begin % 9 + end % (9, 0) + end % (1, 1), True),
            ("runs two others beside each other", begin % 2 + begin % 1 + begin % 3 + end % (3, 0) + end % (1, 0) + end % (1, 1), True),
            ("runs another that fails", begin % 2 + begin % 1 + 'echo "test result: FAILED. 0 passed; 1 failed;"; ' + end % (1, 1), True),
            ("ends after one test", begin % 2 + "exit 0", False),
            ("ends after one test that ran another to its end", begin % 2 + begin % 1 + end % (1, 0), False),
            ("ends after one test that ran two others", begin % 2 + begin % 2 + end % (1, 1) + begin % 1 + end % (1, 0), False),
            ("runs another that says no end", begin % 2 + begin % 9 + end % (1, 1), False),
            ("says an end that nothing began", begin % 2 + end % (1, 0) + end % (1, 1), False),
            ("goes on after its end", begin % 2 + end % (1, 1) + begin % 2 + end % (1, 1), False),
            ("says nothing at all", "exit 0", False),
            ("has more tests than it tells the end of", begin % 3 + end % (1, 1), False),
            ("says that more passed than its log names", begin % 3 + end % (2, 1), False),
        ):
            s, its = outcome([dict(stand_in("ends", says + told), harness=True)])
            expect(
                "a program that %s: status %d" % (what, 0 if right else 1),
                (s, "par_tests.py: it " in its) == ((0, False) if right else (1, True)),
            )
        for what in ("failed a", "failed a <1.5s>", "failed: why a", "failed (time limit exceeded) a <2s>"):
            body = says.replace("ok a", what) + begin % 2 + end % (1, 1)
            s, its = outcome([dict(stand_in("hides", body), harness=True)])
            expect("a program whose log has '%s', and that ends as if all had passed: status 1" % what, s == 1 and "these failed: a\n" in its)
        expect(
            "it runs in its package's folder, which CARGO_MANIFEST_DIR names",
            "in %s at %s" % (os.path.realpath(d), d) in o,
        )
        expect("its output follows a line 'Running'", "     Running tests/ok.rs (" in o)
        s, o = outcome([bad, after, ok], "--pool", "1")
        expect("a failing program: status 1", s == 1)
        expect("it is named at the end", "TEST PROGRAMS FAILED (1 of 3): p:bad" in o)
        expect(
            "it is told in cargo's words, with what runs it again",
            "error: test failed, to rerun pass `-p p --test bad`" in o,
        )
        expect("the others still run", "ran-after-the-failure" in o)
        # Each says when it begins and ends, so the file shows how many ran at a time. One that the lists don't name takes all processors,
        # so twice as many places as processors are room for two of those, and for more of one thread each.
        at_a_time = pathlib.Path(d) / "at-a-time"
        begins = stand_in("begins", 'echo 1 >> "%s"; sleep 0.3; echo -1 >> "%s"' % (at_a_time, at_a_time))
        cut = starts.table(HERE / "long-tests.txt", 3)
        narrow = [name for name, (_, threads) in slow_first() if threads == 1 and name not in cut]
        few = [dict(begins, name=name) for name in narrow[:6]]
        wide = [dict(begins, name="p:wide-%d" % k) for k in range(6)]

        def most(programs, *more):
            at_a_time.write_text("")
            s, _ = outcome(programs, *more)
            now, reached = 0, 0
            for step in at_a_time.read_text().split():
                now += int(step)
                reached = max(reached, now)
            return s, reached

        expect("--pool 1 runs one at a time", len(few) > 2 and most(few, "--pool", "1") == (0, 1))
        expect("--pool 2 runs no more than two at a time", most(few, "--pool", "2") == (0, min(2, PLACES * processors())))
        expect("two that use all processors run at a time, and no third", most(wide, "--pool", "6") == (0, 2))
        # (each share gets the list in another order, as from another machine; a package's library and its program may
        # have one name)
        library, main = (
            {**stand_in(name, "true"), "name": "p:twin"} for name in ("library", "main")
        )
        shares = [
            outcome(list_, "--share", share)
            for list_, share in (
                ([bad, after, ok, library, main], "1/2"),
                ([main, library, ok, bad, after], "2/2"),
            )
        ]
        for name in ("bad", "after", "ok", "library", "main"):
            expect(
                "each program runs in one share, whatever the order of the list",
                [o.count("Running tests/%s.rs (" % name) for _, o in shares]
                in ([0, 1], [1, 0]),
            )
        expect(
            "only the share with the failing program fails",
            sorted(s for s, _ in shares) == [0, 1],
        )
        for share in ("0/2", "3/2", "1", "2/2", "1/10", "25/25"):
            expect(
                "a share that there is not, or that is empty: status 2",
                outcome([ok], "--share", share)[0] == 2,
            )
        # A program that long-tests.txt names. The stand-in lists three tests and two ignored ones, and runs what it is given: $LOSE not,
        # $TWICE twice, and $MORE unasked. $BUSY fails at first and needs a calm machine. Then $INSTEAD runs in its place, if that is set.
        # $HIDES fails too, and the program ends with status 0 all the same.
        large = stand_in(
            "large",
            'if [ "$4" = json ]; then reasons test t::i "' + LONG + '" test t::j "too slow"; exit; fi; '
            'if [ "$1" = --list ]; then [ "$2" = --ignored ] || { printf "%s: test\\n" t::a t::b; echo "t::ab: benchmark"; }; '
            'printf "%s: test\\n" t::i t::j; exit; fi; again=; '
            'while [ "$1" != --exact ]; do [ "$1" != --test-threads=1 ] || again=yes; shift; done; shift; its=; '
            'while [ $# != 0 ] && [ "$1" != --logfile ]; do its="$its $1"; shift; done; '
            '[ ! "$again" ] || its=${INSTEAD-$its}; fails=; n=$(echo $its | wc -w); echo "running $((n)) tests"; '
            'for t in $its; do [ "$again" ] || [ "$t" != "$BUSY" ] || { echo "failed $t" >> "$2"; fails=$t; continue; }; '
            '[ "$t" != "$HIDES" ] || { echo "failed $t <1.5s>" >> "$2"; continue; }; '
            '[ "$t" = "$LOSE" ] || { echo "ok $t" >> "$2"; echo "ran $t"; }; '
            '[ "$t" != "$TWICE" ] || echo "ok $t" >> "$2"; done; [ ! "$MORE" ] || echo "ok $MORE" >> "$2"; '
            '[ ! "$fails" ] || { echo "---- $fails stdout ----"; echo "'
            + CALM
            + '"; echo "test result: FAILED. $((n - 1)) passed; 1 failed; 0 ignored; 0 measured; 0 filtered out"; exit 101; }; '
            'case "$SHORT" in early) exit 0;; child) echo "running $((n)) tests";; count) n=$((n+1));; esac; '
            'echo "test result: ok. $((n)) passed; 0 failed; 0 ignored; 0 measured; 0 filtered out"',
        )
        large = dict(large, name="antt-elab:antt_elab (unit tests)", harness=True)
        names_tests = pathlib.Path(d) / "ignored.txt"
        names_tests.write_text("[%s]\nt::i\n" % large["name"])
        files = [str(pathlib.Path(d) / ("account-%d" % k)) for k in (1, 2, 3)]

        def in_shares(parts, **variables):
            os.environ.update(variables)
            told = [
                outcome([large, ok, after], "--share", "%d/%d" % (k, parts), "--ignored", str(names_tests), "--account", file)
                for k, file in zip(range(1, parts + 1), files, strict=False)
            ]
            for name in variables:
                del os.environ[name]
            return [s for s, _ in told], "".join(o for _, o in told)

        def accounts(parts, *files):
            r = subprocess.run(
                [sys.executable, __file__, "account", str(parts), *files], stdout=subprocess.PIPE, text=True
            )
            return r.returncode, r.stdout

        s, o = in_shares(2)
        expect(
            "the pieces of a large program run each of its tests once, with the ignored ones that are named and no other",
            s == [0, 0] and sorted(re.findall("ran (.*)", o)) == ["t::a", "t::ab", "t::b", "t::i"],
        )
        s, o = accounts(2, *files[:2])
        expect(
            "the accounts of all shares add up",
            s == 0 and "4 tests of %s, each in just one of 2 shares" % large["name"] in o and "2 whole programs" in o,
        )
        expect(
            "one program twice in the list is no division",
            "were not divided well" in outcome([ok, ok])[1] and outcome([ok, ok])[0] == 2,
        )
        expect("the account of one share is missing", accounts(2, files[0])[0] == 1)
        expect("a share is there twice", accounts(2, files[0], files[0], files[1])[0] == 1)
        for why in ("early", "child", "count"):
            s, o = in_shares(1, SHORT=why)
            expect(
                "a piece with the right names but no matching harness end (%s) leaves no account" % why,
                s == [1] and "par_tests.py: it " in o and not pathlib.Path(files[0]).exists(),
            )
        for what, variables in (
            ("does not run", {"LOSE": "t::ab"}),
            ("runs twice", {"TWICE": "t::ab"}),
            ("runs and was not asked for", {"MORE": "t::x"}),
        ):
            s, o = in_shares(1, **variables)
            expect(
                "a test that the program %s fails the run, though the program passes" % what,
                s == [1] and variables.popitem()[1] in o.partition("its own log names")[2],
            )
        s, o = in_shares(3, HIDES="t::a")
        expect(
            "a test that failed by the log of a program that passes fails its share",
            sorted(s) == [0, 0, 1] and "these failed: t::a\n" in o,
        )
        s, o = in_shares(1, BUSY="t::a")
        expect(
            "a piece whose test needs a calm machine runs it again, and it alone",
            s == [0] and "passed alone: t::a\n" in o and sorted(re.findall("ran (.*)", o)) == ["t::a", "t::ab", "t::b", "t::i"],
        )
        for what, variables in (
            ("is left out of a pile with one that runs again", {"LOSE": "t::b"}),
            ("runs in place of the one that is to run again", {"INSTEAD": "t::b"}),
            ("runs again with the one that is to run again", {"INSTEAD": "t::a t::b"}),
            ("is to run again, and nothing runs", {"INSTEAD": ""}),
        ):
            s, o = in_shares(1, BUSY="t::a", **variables)
            expect(
                "a test that %s fails the run" % what,
                s == [1] and "its own log names" in o and "passed alone" not in o,
            )
        in_shares(3)
        expect("shares of another division don't add up", accounts(2, files[0], files[1])[0] == 1)
        # What a machine with one share is handed has to do for that share, and for the division, which asks some programs for their tests.
        three, lst = [large, ok, after], pathlib.Path(d) / "three.json"
        lst.write_text(json.dumps(three))

        def without(lost, *share):
            return outcome([dict(p, program=p["program"] + ".gone" * (p["program"] in lost)) for p in three], *share)

        named, each = {p["program"] for p in three}, []
        for k in (1, 2):
            share = ["--share", "%d/2" % k, "--ignored", str(names_tests)]
            r = subprocess.run([sys.executable, __file__, "needs", str(lst), *share], capture_output=True, text=True)
            each.append(set(r.stdout.splitlines()))
            expect("share %d runs with only the programs that it needs" % k, r.returncode == 0 and without(named - each[-1], *share)[0] == 0)
            for lost in sorted(each[-1]):
                s, o = without({lost}, *share)
                expect("share %d is red without %s" % (k, lost), s != 0 and "No such file" in o)
        expect("each share needs the one that is cut, and not all others", each[0] & each[1] == {large["program"]} and each[0] | each[1] == named)
        # (this one has a single test to run, so just one share starts it, and the other still asks it for its tests)
        lst.write_text(json.dumps([dict(stand_in("one", '[ "$2" = --ignored ] || echo "t::a: test"'), name=large["name"]), ok, after]))
        each = []
        for k in (1, 2):
            r = subprocess.run([sys.executable, __file__, "needs", str(lst), "--share", "%d/2" % k], capture_output=True, text=True)
            each.append({pathlib.Path(p).name for p in r.stdout.splitlines()})
        expect("a share needs one that is cut also if it has no piece of it", all("one" in it for it in each) and each[0] | each[1] == {"one", "ok", "after"})
        # (of three shares one starts neither this program nor its ignored test, and still asks it whether it has the test that the file names)
        lst.write_text(json.dumps([stand_in("whole", '[ "$1" != --list ] || reasons test t::w "' + LONG + '"'), ok, after]))
        of_whole, each = pathlib.Path(d) / "whole.txt", []
        of_whole.write_text("[p:whole]\nt::w\n")
        for k in (1, 2, 3):
            share = ["--share", "%d/3" % k, "--ignored", str(of_whole)]
            r = subprocess.run([sys.executable, __file__, "needs", str(lst), *share], capture_output=True, text=True)
            each.append({pathlib.Path(p).name for p in r.stdout.splitlines()})
        expect("a share needs one whose ignored test is named also if it starts neither", all("whole" in it for it in each))
        # (this one has a harness of its own, which doesn't know --ignored)
        same = stand_in("same", '[ "$1" != --list ] || echo "t::a: test"')
        s, o = outcome([dict(same, name=large["name"]), ok])
        expect("a program that would never start: status 2", s == 2 and "none of them is to run" in o)

        s, o = outcome([killed, ok])
        expect(
            "a program that a signal ends is a failure",
            s == 1
            and "to rerun pass `-p p --test killed`" in o
            and "it ended with status -9" in o,
        )
        calm, other = "m::a", "m::b"

        success = 'echo "ok $4" > "$6"; ' + begin % 1 + end % (1, 0) + "exit 0"

        def fails(*tests, count=None, second=success, logged=None, has=None, passed=1, before=""):
            """One that has a test that passes beside these, which fail. Its log names those in `logged`. It says that it has `has`, and that
            `passed` passed."""
            told = "".join(
                'echo "---- %s stdout ----"; echo "%s"; ' % (t, CALM * (t == calm))
                for t in tests
            )
            log = "".join('echo "failed %s" >> "$2"; ' % t for t in (tests if logged is None else logged))
            failed = len(tests) if count is None else count
            begin = 'echo "ok m::passes" > "$2"; %secho "running %d tests"; ' % (log, has or failed + passed)
            ended = 'echo "test result: FAILED. %d passed; %%d failed; 0 ignored; 0 measured; 0 filtered out"; exit 101' % passed
            body = '[ "$1" = --logfile ] || { %s; }; %s' % (second, begin + before + told + ended % failed)
            return [dict(stand_in("busy", body), harness=True)]

        s, o = outcome(fails(calm))
        expect(
            "a test that needs a calm machine and passes alone: status 0, and it is named",
            s == 0 and "passed alone: " + calm in o and "error:" not in o,
        )
        # (a test can run another program with Rust's harness, and here that has the failed test)
        child = 'echo "running 1 test"; echo "---- %s stdout ----"; echo "%s"; ' % (calm, CALM)
        child += 'echo "test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out"; '
        # (given no name, a program runs all it has)
        everything = 'echo "ok m::passes" > "$5"; %s%sexit 0' % (begin % 1, end % (1, 0))
        # (each is made just before it runs, since all of them are the same file)
        for what, tests, how in (
            ("fails alone too", [calm], {"second": "exit 101"}),
            ("ends early on retry after logging success", [calm], {"second": 'echo "ok $4" > "$6"; exit 0'}),
            ("fails alone too, by the log alone", [calm], {"second": 'echo "failed $4 <1.5s>" > "$6"; exit 0'}),
            ("is not found again", [calm], {"second": 'echo "ok. 1 passed;"; exit 0'}),
            ("fails beside another", [calm, other], {}),
            ("fails beside one that is not told", [calm], {"count": 2}),
            ("fails beside one that only the log names", [calm], {"logged": [calm, other]}),
            ("is told in place of the one that the log names", [calm], {"logged": [other]}),
            ("is told, and the log names none that failed", [calm], {"logged": []}),
            ("fails in a program with more tests than it tells the end of", [calm], {"has": 3}),
            ("fails in a program that says that more passed than its log names", [calm], {"passed": 2}),
            ("fails in a child, and the program ends before its own harness", [], {"has": 3, "before": child + "exit 101; "}),
            ("fails in a child, and the program tells of another that failed", [], {"count": 1, "logged": [other], "before": child}),
            ("isn't named, and none is said to have failed", [], {"second": everything}),
        ):
            s, o = outcome(fails(*tests, **how))
            expect("such a test " + what + ": status 1", s == 1 and "error:" in o)
        s, o = outcome([])
        expect("an empty list: status 2", s == 2)
        s, o = outcome([ok], "--pool", "0")
        expect("a pool of none: status 2", s == 2)
        listed = pathlib.Path(d) / "listed"  # the ignored tests that it lists as devloop.sh's
        some = stand_in(
            "some",
            'if [ "$1 $2 $4" = "--list --ignored json" ]; then reasons test m::other "needs a network" suite m::b "%s"; '
            'for t in $(cat "%s"); do reasons test $t "%s"; done; '
            'elif [ "$3" = m::ab ]; then exit 101; else echo "given: $*"; [ ! "$5" ] || echo "ok $3" > "$5"; fi'
            % (LONG, listed, LONG),
        )
        listed.write_text("m::a")
        names_tests = pathlib.Path(d) / "ignored.txt"

        plain = stand_in("plain", 'echo "plain is given: $*"')

        def ignored(text, has="m::a", option="--ignored"):
            names_tests.write_text(text)
            listed.write_text(has)
            s, o = outcome([some, plain], option, str(names_tests))
            listed.write_text("m::a")
            return s, o

        s, o = ignored("# why\n[p:some]\nm::a\n")
        expect(
            "--ignored hands the program the names, each taken whole",
            s == 0 and "given: --ignored --exact m::a --logfile " in o,
        )
        expect(
            "the program also runs as it does without the option",
            re.search("^given: $", o, re.MULTILINE),
        )
        expect("it says how many ran", "   with the 1 ignored test(s) that" in o)
        expect(
            "a program that the file does not name is given nothing",
            "plain is given: \n" in o,
        )
        s, o = ignored("[p:some]\nm::ab\n", has="m::ab")
        expect(
            "an ignored test that fails fails the run, told with what runs it again",
            s == 1
            and "TEST PROGRAMS FAILED (1 of 3): p:some --ignored" in o
            and "-p p --test some -- --ignored --exact m::ab" in o,
        )
        expect(
            "a program with no name under it: status 2", ignored("[p:some]\n")[0] == 2
        )
        expect(
            "--ignored with a test that the program does not list: status 2",
            ignored("[p:some]\nm::c\n")[0] == 2,
        )
        expect(
            "what is listed as something other than a test is none",
            ignored("[p:some]\nm::b\n")[0] == 2,
        )
        for option in ("--ignored", "--without"):
            for what, text, has, said in (
                ("one test twice and not the other", "m::a\nm::a", "m::a m::ab", "names twice these tests of 'p:some': m::a"),
                ("one and not the other", "m::a", "m::a m::ab", "no gate would run them, these tests of 'p:some': m::ab"),
                ("one that is ignored for another reason", "m::a\nm::other", "m::a", "another reason, these tests of 'p:some': m::other"),
            ):
                s, o = ignored("[p:some]\n%s\n" % text, has, option)
                expect("%s with a file that names %s: status 2" % (option, what), s == 2 and said in o)
        expect(
            "--ignored with a program that is not in the list: status 2",
            ignored("[p:gone]\nm::a\n")[0] == 2,
        )
        expect("a name before any program: status 2", ignored("m::a\n")[0] == 2)
        expect(
            "--ignored and no file: status 2",
            outcome([ok], "--ignored")[0] == 2
            and outcome([ok], "--ignored", str(names_tests) + "-not-there")[0] == 2,
        )
        names_tests.write_text("[p:unwell]\nm::a\n")
        s, o = outcome(
            [stand_in("unwell", 'echo "m::a: test"; exit 3')],
            "--ignored",
            str(names_tests),
        )
        expect(
            "a program that fails when asked for its tests: status 2, told as that",
            s == 2 and "ended with status 3 when asked" in o,
        )
        names_tests.write_text("[p:some]\nm::a\n")
        s, o = outcome([some], "--pool", "2", "--ignored", str(names_tests))
        expect(
            "--pool and --ignored go together",
            s == 0 and "given: --ignored --exact m::a --logfile " in o,
        )
        s, o = outcome([some], "--without", str(names_tests))
        expect(
            "--without starts the program once, with no names, and says so",
            s == 0
            and "--exact" not in o
            and "   1 test programs" in o
            and "without the 1 ignored test(s) that" in o,
        )
        expect(
            "--ignored and --without together: status 2",
            outcome(
                [some], "--ignored", str(names_tests), "--without", str(names_tests)
            )[0]
            == 2,
        )
        names_tests.write_text("[p:some]\nm::c\n")
        expect(
            "--without with a test that the program does not list: status 2",
            outcome([some], "--without", str(names_tests))[0] == 2,
        )
        expect(
            "an option given twice: status 2",
            outcome([ok], "--pool", "2", "--pool", "3")[0] == 2,
        )
        expect(
            "a digit that is no number: status 2", outcome([ok], "--pool", "²")[0] == 2
        )
        gone = dict(ok, name="p:gone", program=str(pathlib.Path(d) / "not-there"))
        s, o = outcome([gone, ok])
        expect(
            "a program that is not there is a failure, told in words",
            s == 1 and "it could not be started" in o and "Traceback" not in o,
        )

    art = lambda pkg, name, kind, test=True, exe="/x": {
        "reason": "compiler-artifact",
        "executable": exe,
        "profile": {"test": test},
        "manifest_path": "/w/%s/Cargo.toml" % pkg,
        "target": {
            "name": name,
            "kind": [kind],
            "src_path": "/w/%s/%s"
            % (pkg, "tests/%s.rs" % name if kind == "test" else "src/lib.rs"),
        },
    }
    names = {"/w/a/Cargo.toml": "a", "/w/b/Cargo.toml": "b"}
    arts = [
        art("a", "a", "lib"),
        art("a", "slow", "test"),
        art("b", "slow", "test"),
        art("a", "a", "bin", test=False),
        art("a", "dep", "lib", exe=None),
        {"reason": "build-finished"},
    ]
    got, unmet = choose(arts, names, ["a:slow"])
    expect(
        "--skip leaves out that package's target alone",
        [p["name"] for p in got] == ["a:a (unit tests)", "b:slow"] and not unmet,
    )
    expect(
        "unit tests are shown as cargo shows them",
        got[0]["shown"] == "unittests src/lib.rs"
        and got[1]["shown"] == "tests/slow.rs",
    )
    expect(
        "each says what runs it again",
        [p["rerun"] for p in got] == ["-p a --lib", "-p b --test slow"]
        and choose([art("a", "tool", "bin")], names, [])[0][0]["rerun"]
        == "-p a --bin tool",
    )
    expect(
        "--skip that names nothing is reported",
        choose(arts, names, ["a:gone"])[1] == ["a:gone"],
    )
    expect(
        "--skip does not take unit tests", choose(arts, names, ["a:a"])[1] == ["a:a"]
    )
    expect(
        "slow-first.txt names each program once",
        len(slow_first()) == len(dict(slow_first())) and slow_first(),
    )
    for w in wrong:
        print("par_tests.py --cases: WRONG: " + w)
    print(
        "   par_tests.py: %s"
        % ("%d case(s) wrong" % len(wrong) if wrong else "its own cases pass")
    )
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    if sys.argv[1:] == ["--cases"]:
        cases()
    elif sys.argv[1:2] == ["build"]:
        build(sys.argv[2:])
    elif sys.argv[1:2] == ["run"]:
        run(sys.argv[2:])
    elif sys.argv[1:2] == ["needs"]:
        needs(sys.argv[2:])
    elif sys.argv[1:2] == ["account"] and sys.argv[2:3] and sys.argv[2].isdecimal():
        add_up(*sys.argv[2:])
    else:
        stop(
            "usage: par_tests.py build LIST [--skip PACKAGE:TARGET]... [--times FILE] -- SCOPE... | run LIST [--pool N] [--ignored FILE | --without FILE] [--share K/N] [--account FILE [--attest SHA256]] [--times FILE] | account N FILE... | --cases"
        )
