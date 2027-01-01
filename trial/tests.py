#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Which tests `uses-direct` touches, by Bazel's own graph, and whether a run has them all.

    tests.py list CHECKOUT [OUTPUT_BASE] asks Bazel and writes tests.txt beside this file
    tests.py check RUN                   fails unless each name in tests.txt has passed or was built in RUN's reports
    tests.py compare OLD_LIST [RUN]      what the two lists don't share, and what a run knows of that

Every test uses the compiler, so a full run is what touches all. This list has those where the change takes a way of its
own, or that say whether it is right:
  theorem   whatever needs the changed crate //compiler/proving/goals:goals, so its proof, those of its callers and of the
            whole compilers
  futures   whatever needs a file that defines a future by `async`, outside comments and the compiler's strings. Only there has a plan
            opaque types, and the change takes the way around them. No source of the library or the compiler does, only
            tests and examples. Scripts that write such a program count too
  folder    all below //tests/prover, //tests/language/futures, //tests/programs/destructors and the tests of statements
The targets are those of a full run on x86-64 by tools/ci/tests.py. RUN is a folder with its 17 parts.
"""
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

LIST = Path(__file__).with_name("tests.txt")
CRATE = "//compiler/proving/goals:goals"
FOLDERS = ("//tests/prover", "//tests/language/futures", "//tests/programs/destructors", "//compiler/proving/statements/tests")
FUTURE = re.compile(r"\basync\s*(unsafe\s+)?(fn\b|move\b|\{|\|)")


def defines_future(path):
    if path.suffix == ".rs" and "tests" not in path.parts:
        return None  # a part of the tools, which are written in Rust
    text = path.read_text(errors="replace")
    if path.suffix in (".rt", ".rs"):
        text = re.sub(r"(?m)//.*$", "", text)
        if "tests" not in path.parts:  # the compiler has the words in its messages, but a test's strings can be programs
            text = re.sub(r'"(\\.|[^"\\])*"', '""', text)
    return FUTURE.search(text)


def results(run):
    found = {}
    for file in sorted(Path(run).glob("**/results-*-of-*.json")):
        for name, result in json.loads(file.read_text()).items():
            found.setdefault(name, set()).add(result["status"])
    return found


def choose(checkout, base=None):
    checkout = Path(checkout).resolve()
    root = checkout / "rattle"
    sys.path.insert(0, str(checkout / "tools/ci"))
    import tests
    start = ["bazelisk"]
    if base:
        program, = Path.home().glob(".cache/rattled/tools/bazelisk-*/bazelisk")
        start = [program, f"--output_user_root={Path.home()}/.cache/rattled/bazel", f"--output_base={base}"]

    def query(expression, *options, check=True):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8") as file:
            file.write(expression)
            file.flush()
            command = [*start, "--host_jvm_args=-Xmx2g", "query", "--noshow_progress", *options, f"--query_file={file.name}"]
            return subprocess.run(command, cwd=root, check=check, stdout=subprocess.PIPE, text=True).stdout.splitlines()

    tests.query = query
    every = tests.all_targets([])
    with_future = set()
    for path in (it for end in ("rt", "rs", "sh", "py") for it in root.glob(f"**/*.{end}")):
        if not {"build", ".git"} & set(path.relative_to(root).parts) and defines_future(path):
            folder = path.parent
            while not (folder / "BUILD.bazel").is_file():
                folder = folder.parent
            package = "" if folder == root else folder.relative_to(root).as_posix()
            with_future.add(f"//{package}:{path.relative_to(folder).as_posix()}")
    files = set(query("kind('source file', //...:*)"))
    known = with_future & files
    why = {}
    for reason, labels in (("folder", {name for name in every if name.split(":")[0].startswith(tuple(f"{it}/" for it in FOLDERS)) or name.split(":")[0] in FOLDERS}),
                           ("futures", set(query(f"rdeps(//..., set({' '.join(sorted(known))}))"))),
                           ("theorem", set(query(f"rdeps(//..., {CRATE})")))):
        for name in labels & every.keys():
            why.setdefault(name, []).append(reason)
    lines = [f"{name}\t{' '.join(why[name])}\t{'test' if every[name]['ruleClass'].endswith('_test') else 'build'}" for name in sorted(why)]
    LIST.write_text("\n".join(lines) + "\n")
    print(len(every), "targets in a full run;", len(lines), "listed;", Counter(reason for it in why.values() for reason in it))
    print(len(with_future), "files with futures, of which no target names", sorted(with_future - files))


def names(file=LIST):
    return {line.split("\t")[0] for line in Path(file).read_text().splitlines()}


def check(run):
    found = results(run)
    wrong = [f"{name}: {', '.join(sorted(found.get(name, []))) or 'no result'}" for name in sorted(names())
             if not found.get(name) or not found[name] <= {"PASSED", "BUILT"}]
    print(*wrong, f"{len(names()) - len(wrong)} of {len(names())} passed", sep="\n")
    sys.exit(bool(wrong) or not names())


def compare(old, run=None):
    before, now = names(old), names()
    print(f"{len(before)} before, {len(now)} now, {len(before & now)} in both")
    found = results(run) if run else {}
    for title, some in (("only before", before - now), ("only now", now - before)):
        print(title, len(some))
        for name in sorted(some):
            print("  ", name, ", ".join(sorted(found.get(name, []))) or "not in that run")


if __name__ == "__main__":
    {"list": choose, "check": check, "compare": compare}[sys.argv[1]](*sys.argv[2:])
