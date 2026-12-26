#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Compiles the programs of Bazel's tests for ARM64, on x86-64, so that run.py can run them there.

    compile.py COMPILER FOLDER PART TARGET...

COMPILER is that of BUILD.bazel. PART is 2/4 for the second quarter of the tests, by their names' order. The tests are
those of a program, of a crate's #[test] functions, and the shell's that run programs. COMPILER has only the baseline
generator, so of a program's twins this takes the one that Bazel builds with that. Bazel says how each crate is
compiled and what the test does. FOLDER gets the programs, the tests' scripts and their files, tests.json, which also
says what couldn't be compiled, and errors.txt.

missing.txt names each test that may be left out, except a twin of one that isn't. It is an error if another one is, or
if one of those compiles now.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from graphlib import TopologicalSorter
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[3]
BUILT = "build/arm64-tests/"
# What the compiler for x86-64 writes. Only that one can list a crate's tests, and it reads only its own interfaces.
LISTED = "build/x86-64-tests/"
TARGET = "--define=target=aarch64-linux"
SIZES = ("foreign_stack", "stack_size", "table_space")
TWIN = "the baseline generator's twin of it is taken"
ONLY_O3 = "only the optimizer builds it"


def bazel(command, expression, *options):
    file = RATTLE / "build" / "expression"
    file.parent.mkdir(exist_ok=True)
    file.write_text(expression, encoding="utf-8")
    words = ["bazelisk", command, "--noshow_progress", *options, f"--query_file={file}"]
    return subprocess.run(words, cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def value(attribute):
    # A boolean one has "false" as a string too.
    if attribute["type"] == "BOOLEAN":
        return attribute.get("booleanValue", False)
    return next((attribute[key] for key in ("stringValue", "stringListValue", "intValue") if key in attribute), None)


def rules(expression):
    found = {}
    for line in bazel("query", expression, "--output=streamed_jsonproto").splitlines():
        rule = json.loads(line).get("rule")
        if rule:
            found[rule["name"]] = {"kind": rule["ruleClass"]} | {it["name"]: value(it) for it in rule["attribute"]}
    return found


def file_of(label):
    """The path of a target below its workspace."""
    return label.removeprefix("//").replace(":", "/").lstrip("/")


def actions(expression):
    """Each action's arguments and its file's contents, by the path of what it writes."""
    options = ("--output=jsonproto", "--include_file_write_contents", TARGET)
    graph = json.loads(bazel("aquery", expression, *options))
    parts = {it["id"]: it for it in graph.get("pathFragments", [])}

    def path(part):
        above = parts[part].get("parentId")
        return (path(above) + "/" if above else "") + parts[part]["label"]

    files = {it["id"]: path(it["pathFragmentId"]) for it in graph.get("artifacts", [])}
    return {files[out]: it for it in graph.get("actions", []) for out in it["outputIds"]}


def after(words, option):
    return [words[i + 1] for i, word in enumerate(words) if word == option]


def below_bin(path):
    return re.sub(r"^bazel-out/[^/]+/bin/", "", path)


def moved(words, folder):
    return [folder + below_bin(word) if word.startswith("bazel-out/") else word for word in words]


def label_in(package, label):
    """The whole label of one that is written in this package."""
    if label.startswith(":"):
        return package + label
    if not label.startswith("//"):
        return f"{package}:{label}"
    return label if ":" in label else f"{label}:{label.rsplit('/', 1)[1]}"


def programs_of(test):
    """The labels of what a test may run, or None for a test of another kind."""
    if test["kind"] == "_run_test":
        return [test["program"]]
    if test["kind"] == "_crate_test":
        return [test["harness"], test["io_harness"]]
    if test["kind"] == "sh_test" and "runs_program" in (test["tags"] or []):
        return test["data"] or []
    return None


def choose(tests, programs):
    """The tests to compile, and why not each other one."""
    chosen, refused = {}, {}
    at_o3 = {name for name, it in tests.items() if it["kind"] == "_crate_test" and programs[it["harness"]].get("o3")}
    crates = {it["crate"] for name, it in tests.items() if it["kind"] == "_crate_test" and name not in at_o3}
    for name, test in tests.items():
        own = [programs[label] for label in programs_of(test) if label in programs]
        if any(program["kind"] != "_binary" for program in own):
            refused[name] = "it has foreign code"
        elif "needs_processor" in (test["tags"] or []):
            refused[name] = "it needs AVX-512"
        elif "manual" in (test["tags"] or []) and "needs_loopback" not in test["tags"]:
            refused[name] = "it runs only when named, since it takes too much memory or disk"
        elif test.get("errors") == "//tests:silent.txt":
            refused[name] = "it tests that a proved program says nothing, and here none is proved"
        elif test["kind"] == "sh_test" or own[0].get("baseline"):
            chosen[name] = test
        elif test["kind"] == "_crate_test":
            if name not in at_o3:
                chosen[name] = test
            else:
                refused[name] = TWIN if test["crate"] in crates else ONLY_O3
        else:
            twin = re.sub(r"\.o3(_crates)?$", "", test["program"]) + ".baseline"
            refused[name] = TWIN if twin in programs else ONLY_O3
    return chosen, refused


def shell_script(name, test):
    """What Bazel runs for a test of the shell."""
    package = name.split(":")[0]

    def path(found):
        return file_of(label_in(package, found[1]))

    words = [re.sub(r"\$\(rootpath ([^)]*)\)", path, word) for word in test["args"] or []]
    return "#!/bin/sh\nexec bash " + " ".join(shlex.quote(word) for word in [file_of(test["srcs"][0]), *words]) + "\n"


def lay_out(roots):
    """Copies the sources of the crates that have other files for ARM64. Bazel makes a folder of links for each."""
    labels = [name for name in rules('kind("_laid_out rule", //targets/...)') if file_of(name) + "/lib.rt" in roots]
    if labels:
        subprocess.run(["bazelisk", "build", "--noshow_progress", TARGET, *labels], cwd=RATTLE, check=True)
    for folder in map(file_of, labels):
        for built in (BUILT, LISTED):
            shutil.copytree(RATTLE / "bazel-bin" / folder, RATTLE / built / folder)


def plan(chosen, programs):
    """The jobs by the path that each writes, and for each test its script, its files, and the jobs of others."""
    jobs = {}
    scripts = {}
    roots = set()
    kinds = 'mnemonic("^(RattleInterface|RattleObject|RattleTestList|FileWrite)$", deps(set({})))'
    for written, action in actions(kinds.format(" ".join(chosen))).items():
        words = action.get("arguments", [])[1:]
        kind = action["mnemonic"]
        if kind == "FileWrite":
            scripts[below_bin(written)] = action.get("fileContents", "")
            continue
        roots.update(below_bin(word) for word in words if word.startswith("bazel-out/") and word.endswith("/lib.rt"))
        output = below_bin(after(words, "--output")[0])  # Bazel lists it by each file that it writes
        if kind == "RattleInterface" or (kind == "RattleObject" and "--baseline" in words):
            jobs[BUILT + output] = moved(words, BUILT)
        if kind in ("RattleInterface", "RattleTestList"):
            jobs[LISTED + output] = moved(words, LISTED)

    lay_out(roots)

    def object_of(interface):
        stem = interface.removesuffix(".rti")
        return next(it for it in (stem + ".baseline.rto", stem + ".rto") if it in jobs)

    def below(words, found):
        for interface in after(words, "--interface"):
            if interface not in found:
                found[interface] = object_of(interface)
                below(jobs[interface], found)
        return found

    def link(label):
        own = BUILT + file_of(label) + ".rto"
        linked = BUILT + file_of(label) + ".linked"
        words = jobs[own]
        names = words[1 : words.index("--threads")]  # the crate's name, its conditions and whether it has checks
        sizes = [
            word
            for size in SIZES
            if programs[label].get(size)
            for word in ("--" + size.replace("_", "-"), str(programs[label][size]))
        ]
        jobs[linked] = ["link", *names, "--unproved", *sizes, "--output", linked, *below(words, {}).values(), own]
        return linked

    planned = {}
    for name, test in chosen.items():
        script = file_of(name) + ".sh"
        made = {file_of(label): link(label) for label in programs_of(test) if label in programs}
        executables = list(made)
        if test["kind"] == "sh_test":
            scripts[script] = shell_script(name, test)
            files = [file_of(label) for label in test["srcs"] + (test["data"] or []) if label not in programs]
        elif test["kind"] == "_crate_test":
            runner, *_, listed = scripts[script].split("exec ")[1].split()[:4]
            made[listed] = LISTED + listed
            files = [runner, *(file_of(label) for label in test["data"] or [])]
            executables.append(runner)
        else:
            # What it compares with can depend on the target, so only the script says that.
            files = [file for file in re.findall(r"(?:\bcmp|<) (\S+)", scripts[script]) if file != "/dev/null"]
        planned[name] = {
            "script": script,
            "text": scripts[script],
            "made": made,
            "files": files,
            "programs": executables,
        }
    return planned, jobs


def reason(errors):
    """The first line that says what is wrong, without names."""
    line = next((line for line in errors.splitlines() if line.startswith("error")), errors.strip()[:200])
    return re.sub(r"`[^`]*`", "`..`", line)


def run_all(compiler, jobs, wanted):
    """Runs the jobs that these need. Returns what went wrong, by job."""
    needs = {}
    writer = {file: job for job, words in jobs.items() for file in [job, *after(words, "--codegen-output")]}

    def visit(job):
        if job not in needs:
            needs[job] = {writer[word] for word in jobs[job] if word in writer} - {job}
            for other in needs[job]:
                visit(other)

    for job in wanted:
        visit(job)
    failed = {}

    def run(job):
        for other in needs[job]:
            if other in failed:
                failed[job] = failed[other]
                return
        sources = [word for word in jobs[job] if word.startswith((BUILT, LISTED)) and word not in writer]
        if not all((RATTLE / file).exists() for file in sources):
            failed[job] = "error: a source that Bazel generates"
            return
        (RATTLE / job).parent.mkdir(parents=True, exist_ok=True)
        try:
            done = subprocess.run(
                [RATTLE / "build/rattle" if job.startswith(LISTED) else compiler, *jobs[job]],
                cwd=RATTLE,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=1200,
            )
        except subprocess.TimeoutExpired:
            failed[job] = "error: it takes more than 20 minutes"
            return
        if done.returncode:
            failed[job] = done.stderr or f"error: the compiler ended with {done.returncode}"

    order = TopologicalSorter(needs)
    order.prepare()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        running = {}
        while order.is_active():
            for job in order.get_ready():
                running[pool.submit(run, job)] = job
            for future in wait(running, return_when=FIRST_COMPLETED).done:
                future.result()
                order.done(running.pop(future))
    return failed


def missing():
    """What missing.txt says: why each test in it may be left out."""
    found, why = {}, None
    for line in Path(__file__).with_name("missing.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("//"):
            found[line] = why
        elif line.startswith("== "):
            why = line.removeprefix("== ")
    return found


def compare(refused, known):
    """Whether just the tests that missing.txt names are left out, each for the reason that it has there."""
    differ = sorted(name for name in refused.keys() | known.keys() if refused.get(name) != known.get(name))
    for name in differ:
        print(f"ERROR: {name}", known.get(name, "not in missing.txt"), refused.get(name, "it compiles"), sep="\n  ")
    return not differ


def count(refused):
    for why, number in Counter(refused.values()).most_common():
        print(f"{number:5} {why}: {', '.join([name for name in refused if refused[name] == why][:5])}")


def main(compiler, folder, part, *targets):
    out = Path(folder).resolve()
    out.mkdir(parents=True)
    for built in (BUILT, LISTED):
        shutil.rmtree(RATTLE / built, ignore_errors=True)

    every = rules(f'kind("_test rule$", set({" ".join(targets)}))')
    tests = {name: test for name, test in every.items() if programs_of(test) is not None}
    others = {name: test["kind"] for name, test in every.items() if name not in tests}
    programs = rules(f"set({' '.join({label for test in tests.values() for label in programs_of(test)})})")
    chosen, refused = choose(tests, programs)
    print(f"{len(every)} tests, of which {len(tests)} run programs, and {len(chosen)} of those are compiled here")
    count(refused)
    left_out = {name: why for name, why in refused.items() if why != TWIN}
    print("not looked at:", ", ".join(f"{number} {kind}" for kind, number in Counter(others.values()).most_common()))
    # Without the tag `runs_program`, one of the shell's may still run a program, so these have their names here.
    print("of the shell's:", ", ".join(sorted(name for name, kind in others.items() if kind == "sh_test")))

    number, parts = map(int, part.split("/"))
    names = sorted(chosen)
    names = names[len(names) * (number - 1) // parts : len(names) * number // parts]
    planned, jobs = plan({name: chosen[name] for name in names}, programs)
    wanted = {job for it in planned.values() for job in it["made"].values()}
    failed = run_all(str(Path(compiler).resolve()), jobs, wanted)

    ready = {}
    errors = {}
    refused = {}
    for name, it in planned.items():
        error = next((failed[job] for job in it["made"].values() if job in failed), None)
        if error:
            refused[name], errors[name] = reason(error), error[:3000]
            continue
        if not all((RATTLE / file).is_file() for file in it["files"]):
            refused[name] = "it needs a file that Bazel generates"
            continue
        for file, source in [*it["made"].items(), *((file, file) for file in it["files"])]:
            (out / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(RATTLE / source, out / file)
        (out / it["script"]).write_text(it["text"], encoding="utf-8")
        ready[name] = {"script": it["script"], "programs": it["programs"]}

    (out / "errors.txt").write_text("\n".join(f"== {name}\n{text}" for name, text in errors.items()), encoding="utf-8")
    (out / "tests.json").write_text(json.dumps({"tests": ready, "refused": refused}, indent=1), encoding="utf-8")
    print(f"part {part}: {len(names)} tests, {len(ready)} compiled, {len(refused)} not")
    count(refused)
    # Each part finds out about its own tests, and about those that Bazel's rules alone leave out.
    known = {name: why for name, why in missing().items() if name in every and (name in names or name not in chosen)}
    sys.exit(not compare(left_out | refused, known) or not ready)


if __name__ == "__main__":
    main(*sys.argv[1:])
