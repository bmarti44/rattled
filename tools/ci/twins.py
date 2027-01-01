#!/usr/bin/env python3
"""Compares test programs that share the step for their verdict with ones that have a step each.

    twins.py COUNT [--OPTION...]    after a build with --define=twins=together, in the same place and with its options
    twins.py all [--OPTION...]      every such program that is built

With no option, it takes those of the full run, `EVERYTHING` in tests.py.

No proof says which executable a step wrote where. If it swapped two, or wrote one twice, every test would still pass, and one
code generator would go untested. So this keeps the files that the tests ran, builds the same programs again with a step for
each, and compares them byte for byte. The commit chooses the programs, so each run takes others. It fails if there are none,
or if a program is there without one of its variants or the other way round. At least one program in a sample must
distinguish two code generators.
"""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import tests

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
KEPT = Path("twins-kept").resolve()


def programs(lines):
    """The names of each program's variants, by the program's label, from what Bazel's query prints."""
    found = {}
    for line in lines:
        rule = json.loads(line)["rule"]
        attributes = {it["name"]: it for it in rule["attribute"]}
        if names := [it["key"] for it in attributes.get("twins", {}).get("stringDictValue", [])]:
            found[rule["name"]] = names
    return found


def folder_of(label):
    return label.removeprefix("//").partition(":")[0]


def files_of(label, names):
    """Where Bazel puts the program and its variants, by their names."""
    folder = folder_of(label)
    return {name: Path(folder, name) for name in [label.partition(":")[2], *names]}


def apart(built, files):
    """Why these can't be from one step, if any is built. Only a step of its own leaves a variant what AnTT checked for it."""
    first, *others = files.values()
    if missing := [it for it in files.values() if not (built / it).is_file()]:
        return [f"{it} isn't there, and others of its program are" for it in missing]
    own = [f"{it} had a step of its own" for it in others if (built / f"{it}.verdict.cache").exists()]
    return own if (built / f"{first}.verdict.cache").is_dir() else [f"{first} had no step", *own]


def chosen(found, commit, count):
    """As many programs with one variant as with several, if there are, in an order that only the commit gives."""
    order = sorted(found, key=lambda label: hashlib.sha256(f"{commit} {label}".encode()).digest())
    several = [label for label in order if len(found[label]) > 1]
    one = [label for label in order if len(found[label]) == 1]
    take = min(len(several), max(count // 2, count - len(one)))
    return several[:take] + one[: count - take]


def differences(built, kept, files):
    """What is wrong with one program: the kept files are from the shared step, and the built ones each from its own."""
    wrong = [f"{it} differs" for it in files.values() if (built / it).read_bytes() != (kept / it).read_bytes()]
    others = [*files.values()][1:]
    return wrong + [f"{it} had no step of its own" for it in others if not (built / f"{it}.verdict.cache").is_dir()]


def alike(kept, files):
    """Whether every executable is the same. Even with two alike a third can show a swap."""
    return len({hashlib.sha256((kept / it).read_bytes()).digest() for it in files.values()}) == 1


def sample(found, commit, count, built):
    """If the shared step left each one's variants identical, check them all and add one that can show a swap."""
    picks = chosen(found, commit, count)
    if picks and all(alike(built, files_of(label, found[label])) for label in picks):
        for other in chosen(found, commit, len(found)):
            if other not in picks and not alike(built, files_of(other, found[other])):
                picks.append(other)
                break
    return {label: found[label] for label in picks}


def target(path):
    """A file's label, including at the top of the workspace."""
    folder = path.parent.as_posix() if path.parent != Path(".") else ""
    return f"//{folder}:{path.name}"


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def main(count, *options):
    query = "attr(twins, '[a-z]', kind('^_binary rule$', //...))"
    found = programs(bazel("query", "--noshow_progress", "--output=streamed_jsonproto", query).splitlines())
    options = options or tests.EVERYTHING
    built = Path(bazel("info", *options, "bazel-bin").strip())
    there = {label: names for label, names in found.items() if any((built / it).exists() for it in files_of(label, names).values())}
    print("\n".join([f"{len(found) - len(there)} programs with variants aren't built here", *sorted(found.keys() - there.keys())]))
    found = there
    if wrong := [line for label, names in found.items() for line in apart(built, files_of(label, names))]:
        return "\n".join(["error: not all of these are from a step for a program and its variants", *wrong])
    if count != "all":
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout
        found = sample(found, commit.strip(), int(count), built)
    if not found:
        return "error: compared 0 executables, since no program with variants is built\n  Build with --define=twins=together first"

    every = {label: files_of(label, names) for label, names in found.items()}
    for files in every.values():
        for it in files.values():
            (KEPT / it).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(built / it, KEPT / it)
    same = [label for label, files in every.items() if alike(KEPT, files)]
    if len(same) == len(every):
        return "error: each program's variants are the same, so this would show nothing"

    targets = Path("twins-targets").resolve()
    targets.write_text("\n".join(target(it) for files in every.values() for it in files.values()), encoding="utf-8")
    bazel("build", "--noshow_progress", "--norun_validations", *options, "--define=twins=apart", f"--target_pattern_file={targets}")
    wrong = [line for files in every.values() for line in differences(built, KEPT, files)]
    print(f"compared {sum(map(len, every.values()))} executables of {len(every)} programs, {len(same)} of these with all alike")
    print("\n".join(sorted(every)))
    return "\n".join(["error: a shared step made something else than separate ones", *wrong]) if wrong else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) > 1 else __doc__)
