#!/usr/bin/env python3
"""Compares test programs that share the step for their verdict with ones that have a step each.

    twins.py all      every such program that tests.py just built in this folder
    twins.py EVERY    one in EVERY of them, and at least one with a single variant and one with several
    twins.py size     in the job before the parts of a full run, says what each of them is to ask for

No proof says which executable a step wrote where. If it swapped two, or wrote one twice, every test would still pass, and one
code generator would go untested. So this keeps the files that the tests ran, builds the same programs again with a step for
each, and compares them byte for byte.

tests.py leaves the targets that it built, and the options, without which Bazel would prove the programs again. Bazel lists the
programs with variants that those targets need. It fails if one isn't there, if a program is there without one of its variants,
or if a step here wrote an executable for a program that Bazel doesn't list. So a part of a full run passes without a comparison
only if it has no such program.

The commit chooses the sample, so each run takes others. With SAMPLE, each program comes up once in 20 runs on average, and about a
third of them not within 20. At least one program in a sample must distinguish two code generators, unless each has only one file
here. If a branch changes what decides which executable goes where, MODE below, its run compares all.
"""

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import earlier
import tests

ROOT = Path(__file__).resolve().parents[2]
RATTLE = ROOT / "rattle"
KEPT = Path("twins-kept").resolve()
# In run 52993165883 the sample would have cost 16.5 of the 130 processor minutes that shared steps save, by the times of its steps.
SAMPLE = 20
CLI = "rattle/compiler/cli"
# What decides which executable a shared step writes where: whole files, or the functions named. A test follows the calls from `run`
# through these four files to find the functions. It can't tell what other files do.
MODE = {
    "rattle/bazel/BUILD.bazel": (),
    "rattle/bazel/choice.bzl": (),
    "rattle/bazel/proofs.bzl": (),
    "rattle/bazel/rules.bzl": (),
    "rattle/tests/defs.bzl": (),
    f"{CLI}/rattle/src/config.rt": (),
    f"{CLI}/rattle/src/main.rt": ("run", "words"),
    f"{CLI}/rattle/src/proofs.rt": ("list_axioms", "verdict", "without_outputs", "write_lists"),
    f"{CLI}/rattle/src/proved.rt": (),
    f"{CLI}/src/arguments.rt": ("check_own", "check_twins", "runtime", "takes_no_value", "words_of_each"),
    f"{CLI}/src/disk.rt": (
        "axioms_beside",
        "begin_executable",
        "begin_numbered",
        "create_executable",
        "end_executable",
        "identity",
        "is_same_file",
        "left_out_beside",
        "numbered_path",
        "remove_old",
        "remove_old_output",
        "split",
    ),
    "tools/ci/twins.py": (),
}


def function(text, name):
    """A Rattle function's text, up to the brace below its first letter."""
    [start] = re.finditer(rf"^( *)(?:pub )?fn {name}\b", text, re.MULTILINE)
    return text[start.start() : text.index(f"\n{start[1]}}}\n", start.end())]


def changed(before, after):
    """What of MODE isn't the same in two commits. If either lacks a file or a function, nobody knows, and this raises an error."""
    found = []
    for file, names in MODE.items():
        texts = [
            subprocess.run(["git", "show", f"{commit}:{file}"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
            for commit in (before, after)
        ]
        if names:
            found += [f"`{name}` in {file}" for name in names if function(texts[0], name) != function(texts[1], name)]
        elif texts[0] != texts[1]:
            found.append(file)
    return found


def size():
    """Writes `all` or SAMPLE for the jobs that compare. They take all if this wrote nothing."""
    try:
        subprocess.run(["git", "fetch", "--quiet", "--depth=1", "origin", "main"], cwd=ROOT, check=True)
        why = f"main has another {' and another '.join(found)}" if (found := changed("FETCH_HEAD", "HEAD")) else ""
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        why = f"the code for that couldn't be compared with main's: {error}"
    if why:
        earlier.tell(f"The parts compare every program that got its verdict in a step with its variants, since {why}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write(f"twins={'all' if why else SAMPLE}\n")


def programs(lines):
    """The names of each program's variants, by the program's label, from what Bazel's query prints."""
    found = {}
    for line in lines:
        rule = json.loads(line)["rule"]
        attributes = {it["name"]: it for it in rule["attribute"]}
        if names := [it["key"] for it in attributes.get("twins", {}).get("stringDictValue", [])]:
            found[rule["name"]] = names
    return found


def files_of(label, names):
    """Where Bazel puts the program and its variants."""
    folder, _, name = label.removeprefix("//").partition(":")
    return [Path(folder, it) for it in [name, *names]]


def target(path):
    """A file's label, including at the top of the workspace."""
    folder = path.parent.as_posix() if path.parent != Path(".") else ""
    return f"//{folder}:{path.name}"


def from_shared_steps(built):
    """Each executable that a step wrote for another program than its own. Only its own has what AnTT checked beside it."""
    found = set()
    for folder, below, files in os.walk(built):
        below[:] = [it for it in below if not it.endswith((".runfiles", ".cache"))]
        for it in files:
            if it.endswith(".verdict") and not Path(folder, f"{it}.cache").is_dir():
                found.add(Path(folder, it).relative_to(built).with_suffix(""))
    return found


def here(listed, targets, built):
    """The files of each program that this folder has, by its label, and why they can't be compared, if so."""
    found, wrong, shared = {}, [], from_shared_steps(built)
    for label, names in listed.items():
        first, *others = files = files_of(label, names)
        # A test may need only one of these, and then Bazel makes no other for it.
        there = [it for it in files if (built / it).is_file()]
        wrong += [f"{it} isn't there, and tests.py was to build it" for it in files if it not in there and target(it) in targets]
        if there:
            found[label] = there
            wrong += [f"{it} had a step of its own" for it in others if it not in shared]
            wrong += [] if (built / f"{first}.verdict.cache").is_dir() else [f"{first} had no step"]
    known = {it for label, names in listed.items() for it in files_of(label, names)}
    return found, wrong + [f"{it} is from another program's step, and Bazel lists none for it" for it in sorted(shared - known)]


def chosen(found, commit, every):
    """One in `every` of the programs with one variant and of those with several, in an order that only the commit gives."""
    order = sorted(found, key=lambda label: hashlib.sha256(f"{commit} {label}".encode()).digest())
    kinds = [[label for label in order if (len(found[label]) > 2) is several] for several in (True, False)]
    return [label for kind in kinds for label in kind[: math.ceil(len(kind) / every)]]


def alike(folder, files):
    """Whether every executable is the same. Even with two alike a third can show a swap."""
    return len({hashlib.sha256((folder / it).read_bytes()).digest() for it in files}) == 1


def sample(found, commit, every, built):
    """If the shared step left each one's variants identical, check them all and add one that can show a swap."""
    picks = chosen(found, commit, every)
    if picks and all(alike(built, found[label]) for label in picks):
        others = [it for it in chosen(found, commit, 1) if it not in picks and len(found[it]) > 1]
        picks += sorted(others, key=lambda it: alike(built, found[it]))[:1]  # if none can, `main` says so
    return {label: found[label] for label in picks}


def differences(built, kept, files):
    """What is wrong with one program: the kept files are from the shared step, and the built ones each from its own."""
    wrong = [f"{it} differs" for it in files if (built / it).read_bytes() != (kept / it).read_bytes()]
    return wrong + [f"{it} had no step of its own" for it in files if not (built / f"{it}.verdict.cache").is_dir()]


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def main(every):
    if every == "size":
        return size()
    if every != "all" and not (every.isdecimal() and int(every)):
        return __doc__
    targets, options = (Path(it).read_text(encoding="utf-8").splitlines() for it in ("targets", "options"))
    if tests.TOGETHER not in options:
        return f"error: this is about a build with {tests.TOGETHER}, and tests.py had only: {' '.join(options)}"
    needed = f"attr(twins, '[a-z]', kind('^_binary rule$', deps(set({' '.join(targets)}))))"
    listed = programs(tests.query(needed, "--output=streamed_jsonproto"))
    built = Path(bazel("info", *options, "bazel-bin").strip())
    found, wrong = here(listed, set(targets), built)
    if wrong:
        return "\n".join(["error: not all of these are from a step for a program and its variants", *wrong])
    if not found:
        said = "no program with variants for these targets, and no step here wrote one for another"
        if listed:  # `here` would have named a file that tests.py was to build
            said = (
                f"{len(listed)} programs with variants for these targets, but none was to be built, and none of their files is here"
            )
        print(f"Compared none: Bazel lists {said}")
        return 0
    if every != "all":
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True).stdout
        found = {label: found[label] for label in sample(found, commit.strip(), int(every), built)}
    if not found:
        return "error: compared 0 executables, though there are programs with variants"

    for files in found.values():
        for it in files:
            (KEPT / it).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(built / it, KEPT / it)
    several = [files for files in found.values() if len(files) > 1]  # a test of another folder may need only one
    same = [files for files in several if alike(KEPT, files)]
    if several and len(same) == len(several):
        return "error: each program's variants are the same, so this would show nothing"

    again = Path("twins-targets").resolve()
    again.write_text("\n".join(target(it) for files in found.values() for it in files), encoding="utf-8")
    bazel("build", "--noshow_progress", "--norun_validations", *options, "--define=twins=apart", f"--target_pattern_file={again}")
    wrong = [line for files in found.values() for line in differences(built, KEPT, files)]
    print(f"Compared {sum(map(len, found.values()))} executables of {len(found)} of the {len(listed)} programs with variants here")
    print(f"{len(same)} of these have all alike", *sorted(found), sep="\n")
    return "\n".join(["error: a shared step made something else than separate ones", *wrong]) if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else __doc__)
