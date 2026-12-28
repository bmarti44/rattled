#!/usr/bin/env python3
"""TRIAL. What it costs the kernels to check the whole library's proofs again, beside what it takes to make them.

This proves //library/std and all below it from nothing, prints how long each proof step took, and has antt-core check their
files on the same machine: with the kernel that a proof step uses, and with both.
"""

import gzip
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent / "rattle"
OUT = Path("out").resolve()
CRATES = ("core", "global", "os", "alloc", "access", "heap", "std")  # each after those that it uses


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def kernel(core, which, title, threads, folders):
    words = ["/usr/bin/time", "-f", "TIME %e s, processor %U + %S s, %M KiB", str(core), "--kernel", which, "-j", str(threads)]
    words += ["--step-limit", "400000000000", "--memory-limit", "256GiB", "--arena-nodes", "4000000000"]
    words += ["--allow-native-ext", "nat,char,string", "--allow-axioms", "Prim.Axiom.ac,Prim.Axiom.lem", "--hashes", *map(str, folders)]
    done = subprocess.run(words, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", check=False)
    print(f"-- kernel {which}, {title}, {threads} threads: status {done.returncode}: {done.stderr[-500:]}", flush=True)
    return done.returncode


def main():
    OUT.mkdir(exist_ok=True)
    began = time.monotonic()
    profile = OUT / "profile.gz"
    bazel("build", "--noshow_progress", f"--profile={profile}", "//library/std", "//bazel:checked_linux_logic")
    print(f"the library is proved after {time.monotonic() - began:.0f} s", flush=True)
    made = RATTLE / "bazel-bin"
    logics = [it.resolve() for it in made.glob("bazel/checked_linux_logic*") if it.is_dir()][:1]
    library = [(made / f"library/{name}/{name}.{step}.cache").resolve() for name in CRATES for step in ("contracts", "theorem")]
    print("logic:", [it.name for it in logics], "missing:", [str(it) for it in library if not it.is_dir()], flush=True)
    for it in library:
        files = list(it.rglob("*.oantt"))
        print(f"{it.name:28} {len(files):5} files, {sum(file.stat().st_size for file in files) / 1e6:7.1f} MB")

    options = ["--@rules_rust//rust/toolchain/channel=nightly"]
    root = Path(bazel("info", "execution_root").strip())
    core = OUT.parent / "tool-antt-core"
    # Another option could take the library's results away, so they are copied first.
    copy = Path("/mnt/kernels") if os.access("/mnt", os.W_OK) else OUT.parent / "kernels"
    folders = []
    for number, it in enumerate([*logics, *library]):
        to = copy / f"{number:02}-{it.name}"
        shutil.copytree(it, to)
        folders.append(to)
    bazel("build", "--noshow_progress", *options, "@antt_src//:antt-core")
    asked = bazel("cquery", *options, "--output=files", "@antt_src//:antt-core").split()[0]
    shutil.copyfile(root / asked, core)
    core.chmod(0o755)
    bazel("shutdown")

    with gzip.open(profile) as text:
        events = json.load(text)["traceEvents"]
    total = 0
    for it in events:
        name = it.get("name", "")
        if it.get("cat") == "action processing" and name.startswith(("Checking the contracts of", "Checking the theorem of")):
            seconds = it["dur"] / 1e6
            total += seconds
            print(f"{seconds:7.1f} s  {name}")
    print(f"{total:7.1f} s  all contracts and theorem steps", flush=True)

    status = 0
    for which, threads in (("new", 4), ("new", 1), ("both", 4)):
        status |= kernel(core, which, "the logic alone", threads, folders[:1])
        status |= kernel(core, which, "the logic and core", threads, folders[:3])
        status |= kernel(core, which, "the logic and the library", threads, folders)
    raise SystemExit(status)


main()
