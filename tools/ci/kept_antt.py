#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""AnTT as Bazel compiles it, made once for each change of its sources and taken by every job and later run.

    kept_antt.py find       takes the one that an earlier run of ours kept, if there is one
    kept_antt.py settled    does so too, but rather one that a full run has compared, if main has that run's commit
    kept_antt.py make       compiles it from source and packs it. With TARGETS, only if one of these needs it
    kept_antt.py take       puts it where Bazel finds it, before the first build. If it can't, it compiles AnTT here
    kept_antt.py program    unpacks only the program, for use-antt
    kept_antt.py compare    after a build from source, fails unless that gave the same files

A build of @antt_src//:antt compiles the program, all of AnTT's libraries, which the compiler's facade links too, and a few
tools that compile them. `make` packs every file that these steps write and Bazel's own record of them, its action cache.
Bazel takes a file in place of a step only if the record has the step's command, environment and all inputs, and the file has
the hash that it had there. So after a change it compiles what the change touches, and so it does if a file is missing.

The packed list has the SHA-256 of each file, and the job that packed it passes the list's own hash on by itself, as FILES.
`take` writes no file that isn't in the list with these bytes. The record says nothing about a file that isn't there, so no
proof comes in this way. Another job compiles AnTT from the commit alone, and `compare` fails unless that gives the same list.
Nothing here says that a kept one is right. That comparison does. If an earlier run made it with the same files, and all of
that run passed, a branch's run takes the AnTT as settled. Then it doesn't compare again, and doesn't keep it for later runs.
So a settled one goes a week after a run compared it, and then AnTT is compiled and compared again.

Bazel's --disk_cache would be the usual way to hand steps on. But Bazel 9.3.1 doesn't look at the hash of what it takes from
there, and once a build is without that option, it makes all these steps again. With it, proofs would fill the disk twice.
"""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

import earlier
import shared_library

CI = Path(__file__).resolve().parent
RATTLE = CI.parents[1] / "rattle"
KEPT = "build/kept-antt"
ARCHIVE, LIST = "antt.tar", "files"
TARGET = "@antt_src//:antt"
PROGRAM = "/bin/external/+antt_src+antt_src/antt"  # the end of its path
# What compiles or runs a program. Bazel does the others itself, in no time.
STEPS = {"Rustc", "CargoBuildScriptRun", "CppCompile", "CppArchive"}
RECORD = "action_cache"  # Bazel's folder for it, below the output base
RECORDS = {f"{RECORD}/{name}.blaze" for name in ("action_cache", "filename_index", "timestamp")}
OUTPUTS = "execroot/_main/bazel-out"
LARGEST = 2_000_000_000  # bytes of all files
FOLDER = "folder"  # in place of a hash, for the folder that a script gets. Many leave it empty, and then Bazel still looks for it.
LINE = re.compile(rf"([0-9a-f]{{64}}|{FOLDER})  ([\w.+-]+/bin/external/(?:[\w.+-]+/)*[\w.+-]+)")
WRONG = (OSError, ValueError, KeyError, subprocess.CalledProcessError, tarfile.TarError, zipfile.BadZipFile, EOFError)


def bazel(*words):
    subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True)


def asked(*words):
    return subprocess.run(words, cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def output_base():
    return Path(asked("bazelisk", "info", "output_base").strip())


def system():
    """What a program gets from the machine that links it. These are the versions of its C compiler, linker and C library."""
    if sys.platform == "darwin":
        return asked("cc", "--version") + asked("xcrun", "--show-sdk-build-version")
    return asked("dpkg-query", "--show", "binutils*", "gcc-1*", "libc6*", "libgcc-*")


def name():
    """So one is taken only for the same sources, made by this script, on a machine whose own part is the same."""
    parts = asked(CI / "compiler-inputs", "antt"), Path(__file__).read_text(encoding="utf-8"), system()
    key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    return f"antt-{platform.machine()}-{sys.platform}-{key[:16]}"


def output(**values):
    if place := os.environ.get("GITHUB_OUTPUT"):
        with open(place, "a", encoding="utf-8") as stream:
            stream.writelines(f"{key}={value}\n" for key, value in values.items())


def hashed(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read(text):
    """The SHA-256 of each file, or else FOLDER, by its path below bazel-out."""
    found = [LINE.fullmatch(line) for line in text.splitlines()]
    files = {match[2]: match[1] for match in found if match and ".." not in match[2].split("/")}
    if len(files) != len(found) or sum(path.endswith(PROGRAM) for path in files) != 1:
        raise ValueError("the list of AnTT's files isn't as `make` writes it")
    return files


def contents(text):
    """The same, but only what the archive has, by its name there."""
    return {f"{OUTPUTS}/{path}": digest for path, digest in read(text).items() if digest != FOLDER}


def written():
    """The list of the files that Bazel has written for AnTT, by what it says of the steps."""
    ask = ("aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false", f"deps({TARGET})")
    graph = json.loads(asked("bazelisk", *ask))
    parts = {part["id"]: part for part in graph["pathFragments"]}

    def path_of(number):
        part = parts[number]
        return (f"{path_of(part['parentId'])}/" if "parentId" in part else "") + part["label"]

    paths = {it["id"]: path_of(it["pathFragmentId"]) for it in graph["artifacts"]}
    made = {paths[number] for action in graph["actions"] if action["mnemonic"] in STEPS for number in action["outputIds"]}
    root, lines = (RATTLE / "bazel-out").resolve(), {}
    for path in made:
        place = root / path.removeprefix("bazel-out/")
        if place.is_dir():
            lines[str(place.relative_to(root))] = FOLDER
        for file in [place, *place.rglob("*")]:
            if file.is_symlink():
                raise ValueError(f"{file} is a link, which can't be kept")
            if file.is_file():  # Bazel may have a list of headers only in its memory
                with file.open("rb") as stream:
                    lines[str(file.relative_to(root))] = hashlib.file_digest(stream, "sha256").hexdigest()
    text = "".join(f"{digest}  {path}\n" for path, digest in sorted(lines.items()))
    read(text)
    return text


def needed(targets):
    """Whether Bazel compiles AnTT for one of them. If it can't say, the step that tests them tells why."""
    words = " ".join(word for word in targets if not word.startswith("-"))
    try:
        return bool(asked("bazelisk", "query", "--noshow_progress", f"{TARGET} intersect deps(set({words}))").strip())
    except subprocess.CalledProcessError:
        return False


def make():
    if (targets := os.environ.get("TARGETS", "").split()) and not needed(targets):
        print("None of the targets needs AnTT")
        return
    bazel("build", "--noshow_progress", TARGET)
    text, base = written(), output_base()
    bazel("shutdown")  # so that all of its record is on the disk
    folder = RATTLE / KEPT
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    with tarfile.open(folder / ARCHIVE, "w", dereference=True) as archive:  # two names of one file become two files
        for member in [*sorted(RECORDS), *sorted(contents(text))]:
            archive.add(base / member, member)
    (folder / LIST).write_text(text, encoding="utf-8")
    print(text, system(), sep="\n")
    size = (folder / ARCHIVE).stat().st_size
    earlier.tell(f"Compiled AnTT from source. It has {len(contents(text))} files, {size / 1e6:.0f} MB")
    output(name=name(), key=name().rpartition("-")[2], files=hashed(text))


def unpack(folder, listed, wanted):
    """Writes Bazel's record and what is in the list with the same bytes. Anything else makes the whole archive worthless."""
    text = (RATTLE / KEPT / LIST).read_text(encoding="utf-8")
    if listed and hashed(text) != listed:
        raise ValueError("its list isn't the one that the first job named")
    files = contents(text)
    names, seen, total = RECORDS | files.keys(), set(), 0
    with tarfile.open(RATTLE / KEPT / ARCHIVE, "r|") as archive:
        for member in archive:
            total += member.size
            if member.name not in names or not member.isreg() or total > LARGEST:
                raise ValueError(f"the archive has {member.name}, which it shouldn't")
            seen.add(member.name)
            target = folder / member.name if wanted(member.name) else Path(os.devnull)
            target.parent.mkdir(parents=True, exist_ok=True)
            digest, source = hashlib.sha256(), archive.extractfile(member)
            with target.open("wb") as stream:
                while block := source.read(1 << 20):
                    digest.update(block)
                    stream.write(block)
            if digest.hexdigest() != files.get(member.name, digest.hexdigest()):
                raise ValueError(f"{member.name} has other bytes than the list says")
            if member.name in files and wanted(member.name):
                target.chmod(0o555)  # as Bazel leaves its outputs
    if seen != names:
        raise ValueError(f"the archive lacks {min(names - seen)}")
    return text


def find(first=lambda run: False):
    """Reads all of it, so that this run doesn't hand on a damaged one."""
    try:
        key = name()
        if not (copies := earlier.artifacts(key)):
            raise ValueError(f"no earlier run has {key}")
        # A busy day leaves many copies, and each costs three questions.
        settled = next((it for it in copies[:10] if first(it["workflow_run"])), None)
        run = (settled or copies[0])["workflow_run"]["id"]
        earlier.fetch(settled or copies[0], RATTLE / KEPT)
        text = unpack(RATTLE, None, wanted=lambda name: False)
    except WRONG as why:
        shutil.rmtree(RATTLE / KEPT, ignore_errors=True)
        earlier.tell(f"No AnTT to take: {why}")
        return
    earlier.tell(f"Taking {key} from run {run}{', which settled it' if settled else ''}")
    print(text)
    output(name=key, key=key.rpartition("-")[2], files=hashed(text), settled=run if settled else "")


def settled():
    """All that such a run keeps under this name has gone through its comparison, or that run wouldn't be green."""
    find(first=shared_library.complete)


def take():
    """No build has run in this job yet. The files get their places only once all of them are there and right."""
    if not (listed := os.environ.get("FILES")):
        earlier.tell("No job handed AnTT over. Bazel compiles it here when it needs it")
        return
    try:
        base = output_base()
        if (base / RECORD).exists() or (base / OUTPUTS).exists():
            raise ValueError("Bazel has built something here already")
        with tempfile.TemporaryDirectory(dir=base) as work:
            text = unpack(Path(work), listed, wanted=lambda name: True)
            for path, digest in read(text).items():
                if digest == FOLDER:
                    Path(work, OUTPUTS, path).mkdir(parents=True, exist_ok=True)
            (base / OUTPUTS).parent.mkdir(parents=True, exist_ok=True)
            Path(work, OUTPUTS).rename(base / OUTPUTS)
            Path(work, RECORD).rename(base / RECORD)
        print(f"Bazel finds AnTT compiled, in {len(contents(text))} files")
    except WRONG as why:
        earlier.tell(f"This job compiles AnTT itself: {why}")
        bazel("build", "--noshow_progress", TARGET)
        compare()
    finally:
        shutil.rmtree(RATTLE / KEPT, ignore_errors=True)


def program():
    """For a large machine, whose Bazel compiles Rust with other options and so finds none of the rest."""
    try:
        if not (listed := os.environ.get("FILES")):
            raise ValueError("no job handed it over")
        with tempfile.TemporaryDirectory(dir=RATTLE / "build") as work:
            unpack(Path(work), listed, wanted=lambda name: name.endswith(PROGRAM))
            [file] = Path(work, OUTPUTS).glob(f"*{PROGRAM}")
            file.rename(RATTLE / "build/antt")
    except WRONG as why:
        earlier.tell(f"This job compiles AnTT itself: {why}")
    finally:
        shutil.rmtree(RATTLE / KEPT, ignore_errors=True)


def compare():
    text = written()
    print(text, system(), sep="\n")
    if not (listed := os.environ.get("FILES")):
        earlier.tell("No job handed AnTT over, so each compiles it. The log has the files that this gave here")
    elif hashed(text) == listed:
        earlier.tell(f"Compiled again, AnTT has the same bytes in all {len(contents(text))} files")
    else:
        # The log of the job that handed it over has the other list, and the versions of what that machine links with.
        sys.exit("error: the tests ran with another AnTT. If you start all jobs again, this run compiles its own")


if __name__ == "__main__":
    ACTIONS = {it.__name__: it for it in (find, settled, make, take, program, compare)}
    if len(sys.argv) != 2 or sys.argv[1] not in ACTIONS:
        sys.exit(__doc__)
    ACTIONS[sys.argv[1]]()
