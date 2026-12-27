#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""second_reading.py ANTT FOLDER: reads each AnTT library that we ship twice, before a release.

What a text means must not turn on how AnTT happens to read it. Upstream's antt/tools/second-reading reads one library
again with such accidents turned the other way, and has the kernel compare. This does it for all of them, after the
tool's own controls. All of it takes about 10 minutes and 3 GiB.

ANTT is a build with antt/tools/cfg/second-reading.toml, and FOLDER gets the logs and what moved.
Exit status: 0 nothing moved that a text can read, 1 something did, 2 something wasn't read whole."""

import collections
import concurrent.futures
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run", ROOT / "antt/tools/second-reading/run.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

SETS = tool.EVERY.split(";")
# Two groups can have libraries of one name, so each has a cache of its own.
GROUPS = {
    "libraries": ["antt/lib", "antt/port", "rattle/logic", "x86-model"],
    "compiler": ["rattle/compiler", "rattle/build/mounts", "rattle/bootstrap", "rattle/targets/chosen"],
    "reference": ["rattle/reference"],
}
NOT_SHIPPED = {"tests", "example", "examples", "universes"}
# Each target's library is mounted as `targets/chosen`, which is x86-64's here. So one that names another isn't read.
ANOTHERS = re.compile(r'"//targets/(?!x86_64-linux:)[\w-]+:target"')
LIMITS = {"RattleMiniProof": ["--step-limit", "400000000000", "--memory-limit", "256GiB"]}  # as in reference/check.sh

Library = collections.namedtuple("Library", "folder name source below")


def library(folder):
    said = json.loads((folder / "antt-project.json").read_text())
    below = [(folder / it).resolve() for it in said.get("mounts", {}).values()]
    return Library(folder, said["name"], said.get("src", "src"), below)


def is_anothers(folder):
    build = folder / "BUILD.bazel"
    return build.exists() and bool(ANOTHERS.search(build.read_text(encoding="utf-8")))


def libraries(root, tops):
    """The libraries in these folders, and in a list of its own with all that they mount, lower ones first."""
    own = [
        file.parent.resolve()
        for top in tops
        for file in sorted((root / top).rglob("antt-project.json"))
        if "antt.lib" not in file.parts and not NOT_SHIPPED & set(file.relative_to(root).parts) and not is_anothers(file.parent)
    ]
    found, ordered = {}, []

    def add(folder):
        if folder not in found:
            found[folder] = library(folder)
            for it in found[folder].below:
                add(it)
            ordered.append(found[folder])

    for folder in own:
        add(folder)
    names = collections.Counter(it.name for it in ordered)
    assert max(names.values(), default=0) < 2, f"two libraries of one name: {names.most_common(2)}"
    return [found[it] for it in dict.fromkeys(own)], ordered


def read_by_none(root, groups):
    """The libraries that a group loads and that no group reads twice."""
    own, ordered = zip(*(libraries(root, tops) for tops in groups.values()))
    read = {it.folder for some in own for it in some}
    return sorted({str(it.folder.relative_to(root)) for some in ordered for it in some if it.folder not in read})


def files(cache):
    return {it.relative_to(cache) for it in cache.rglob("*") if it.is_file() or it.is_symlink()}


def check(antt, it, words, log, **variables):
    with log.open("w") as out:
        words = [antt, "check", *LIMITS.get(it.name, []), *words, it.source]
        environment = {**os.environ, "ANTT_FLIP": "", **{name: str(value) for name, value in variables.items()}}
        return subprocess.run(words, cwd=it.folder, env=environment, stdout=out, stderr=out).returncode


def read_twice(antt, it, cache, written, out):
    """The lines of upstream's tool, with those below the library from `cache` and its own files out of it."""
    own = out / f"{it.name}.cache"
    shutil.copytree(cache, own, copy_function=os.link, symlinks=True)
    for file in files(own):
        if file in written or file.name.startswith(it.name + "."):
            (own / file).unlink()
    variables = {"ANTT_CACHE_DIR": own, "ANTT_READING_SHUTS_THE_CACHE": 1, "ANTT_READING_OF": it.name + "."}
    text, first, words = f"{it.folder.relative_to(ROOT)}:.", out / f"{it.name}.first", ["--allow-holes", "-j", "1"]
    status = check(antt, it, words, out / f"{it.name}.first.log", ANTT_READING_OUT=first, **variables)
    if not first.exists():
        return [[text, "", "no report", f"exit status {status}"]]
    lines = []
    for number, flips in enumerate(SETS):
        report, log = out / f"{it.name}.{number}.report", out / f"{it.name}.{number}.log"
        again = {"ANTT_FLIP": flips, "ANTT_READING_IN": first, "ANTT_READING_REPORT": report}
        status = check(antt, it, words, log, **variables, **again)
        these = tool.taken(report, text, flips, f"exit status {status}")
        counts = tool.tally(these)[1]
        if counts["admitted"] != counts["rows"]:
            these.append([text, flips, "no report", "some declarations weren't admitted"])
        lines += these
    first.unlink()
    shutil.rmtree(own)
    return lines


def read_group(antt, group, out):
    own, ordered = libraries(ROOT, GROUPS[group])
    out.mkdir()
    cache, before, written = out / "cache", set(), {}
    cache.mkdir()
    for it in ordered:
        log = out / f"{it.name}.log"
        if check(antt, it, ["-j", "4"], log, ANTT_CACHE_DIR=cache):
            print(f"{it.name} doesn't check:", *log.read_text(errors="replace").splitlines()[-15:], sep="\n  ")
            return 2
        now = files(cache)
        before, written[it.name] = now, now - before
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        each = pool.map(lambda it: read_twice(antt, it, cache, written[it.name], out), own)
        lines = [line for some in each for line in some]
    (out / "lines.tsv").write_text("".join("\t".join(line) + "\n" for line in lines))
    shutil.rmtree(cache)
    loud = [line for line in lines if tool.is_read(line)]
    print(f"{group}: {len(own)} libraries, {tool.tally(lines)[1]['items']} items compared, {len(loud)} moved or weren't read")
    print(*("  " + "  ".join(line)[:500] for line in loud[:25]), sep="\n")
    return 2 if any(line[2] == "no report" for line in loud) else int(bool(loud))


def main(antt, out):
    antt, out = pathlib.Path(antt).resolve(), pathlib.Path(out).resolve()
    out.mkdir(parents=True)
    # Some mount what Git doesn't hold.
    (ROOT / "x86-model/antt.lib").unlink(missing_ok=True)
    (ROOT / "x86-model/antt.lib").symlink_to(ROOT / "antt/lib")
    subprocess.run(["rattle/bootstrap/mounts/generate.sh"], cwd=ROOT, check=True)
    tops = [ROOT / top for some in GROUPS.values() for top in some]
    others = {it.parent for top in tops for it in top.rglob("antt-project.json") if is_anothers(it.parent)}
    print("Not read, since they are for another target:", *sorted(it.relative_to(ROOT) for it in others), sep="\n  ")
    if forgotten := read_by_none(ROOT, GROUPS):
        print("These are loaded, and in no group that is read twice:", *forgotten, sep="\n  ")
        return 2
    if failed := tool.controls(antt, out):
        print("The tool's own controls fail, so nothing else was read:", *failed, sep="\n  ")
        return 2
    return max(read_group(antt, group, out / group) for group in GROUPS)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
