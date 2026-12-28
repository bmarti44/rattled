#!/usr/bin/env python3
"""TRIAL. How much of the library's proofs the states of `main` have in common, one merge after the other.

    chain.py COMMIT...

For each commit, oldest first, its own compiler proves //library/std and all below it with Bazel. Each proof step starts from
the files that antt wrote for the commit before. This says which files were taken and which were made, and, by the hashes in
their heads, whether a module that was made anew has the same terms (`source`) or the same result (`content`) as before. antt
takes no file that another build of itself wrote, so after an edit of antt all are made, but the hashes can be compared.

The last commit is proved once more from nothing. Its results have to be the same bytes. Then the kernels check all of it.
"""

import collections
from collections import Counter
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE, WORK, OUT = Path("tree").resolve(), Path("/tmp/chain"), Path("out").resolve()
RATTLE = TREE / "rattle"
TARGET = "//library/std"
KINDS = ("needs", "answers", "gathered", "goals", "checks", "proofs", "theorems", "contracts", "src", "private")
TOKEN = os.environ.pop("GH_TOKEN", "")  # only for getting the compilers
rows = []


def run(*words, cwd=RATTLE, **more):
    return subprocess.run([str(it) for it in words], cwd=cwd, check=True, text=True, **more)


def kind(name):
    return next((it for it in KINDS if f"-{it}" in name), "other")


def head(file):
    """The lines of a checked file that say what it was made from and what it holds."""
    found = {}
    with file.open("rb") as text:
        for line in text.read(3000).split(b"\n"):
            words = line.split(b" ", 2)
            if words[0] == b"--@" and len(words) == 3 and words[1] in (b"source", b"content", b"kernel"):
                found[words[1].decode()] = words[2].decode()
    return found


def compiler(commit):
    run("git", "clean", "-ffdxq", cwd=TREE)
    run("git", "checkout", "-q", "-f", commit, cwd=TREE)
    began = time.monotonic()
    with (OUT / f"compiler-{commit}").open("w") as said:
        run(TREE / "tools/ci/get-compiler", TREE, "trial", cwd=TREE, stdout=said, stderr=subprocess.STDOUT, env={**os.environ, "GH_TOKEN": TOKEN})
    to = WORK / f"rattle-{commit}"
    shutil.copy(RATTLE / "build/rattle", to)
    to.chmod(0o755)
    print(f"the compiler took {time.monotonic() - began:.0f} s", flush=True)
    return to


def prove(real, keep):
    """Proves the library with this compiler. Returns the seconds that Bazel took."""
    for it in ("new", "files"):
        shutil.rmtree(WORK / it, ignore_errors=True)
    (WORK / "steps").unlink(missing_ok=True)
    text = (HERE / "step.sh").read_text().replace("REAL", str(real), 1).replace("WORK", str(WORK), 1).replace("KEEP", keep, 1)
    # Else Bazel would find nothing to do for the same commit again.
    (RATTLE / "build/rattle").write_text(text + f"# {time.time()}\n")
    (RATTLE / "build/rattle").chmod(0o755)
    began = time.monotonic()
    run("bazelisk", "build", "--noshow_progress", "--define", "checked=off", TARGET)
    return time.monotonic() - began


def state(folder, key):
    """The files that the step has used: name, size, whether it was made now, and the head."""
    *lines, began = (WORK / "files" / key).read_text().splitlines()
    used, unread = {}, 0
    for line in lines:
        seen, written, size, name = line.split(" ", 3)
        is_made = float(written) >= float(began)
        if not is_made and float(seen) < 1000:
            unread += 1
            (folder / key / name).unlink()
            continue
        used[name] = (int(size), is_made, head(folder / key / name))
    return used, unread


def compare(commit, before):
    now, total = {}, collections.Counter()
    print(f"{'step':34} {'kept?':8} {'s':>6} {'files':>6} {'MB':>7} | {'taken':>6} {'MB':>7} | made, by what they have in common with the file before: "
          "same terms and result, same result, other, new (files/MB)")
    for line in (WORK / "steps").read_text().splitlines():
        key, taken, began, ended, user, system = line.split()
        used, unread = state(WORK / "new", key)
        now[key] = used
        old = before.get(key, {})
        count, size, kinds = collections.Counter(), collections.Counter(), collections.Counter()
        for name, (bytes_, is_made, its) in used.items():
            was = old.get(name)
            if not is_made:
                what = "taken"
            elif was is None:
                what = "new"
            elif was[2].get("source") == its.get("source") and was[2].get("content") == its.get("content"):
                what = "same"
            elif was[2].get("content") == its.get("content"):
                what = "same result"
            else:
                what = "other"
            count[what] += 1
            size[what] += bytes_
            if what not in ("taken", "same"):
                kinds[f"{what}: {kind(name)}"] += bytes_
        seconds, processor = float(ended) - float(began), float(user) + float(system)
        made = ", ".join(f"{count[it]}/{size[it] / 1e6:.0f}" for it in ("same", "same result", "other", "new"))
        print(f"{key:34} {taken:8} {seconds:6.1f} (processor {processor:6.1f}) {len(used):6} {sum(size.values()) / 1e6:7.0f} | {count['taken']:6} {size['taken'] / 1e6:7.0f} | {made}"
              f"  {[(it, round(n / 1e6, 1)) for it, n in kinds.most_common(4)]}; {unread} not looked at")
        rows.append(dict(commit=commit, key=key, kept=taken, seconds=seconds, count=count, size=size, unread=unread, kinds=kinds))
        total.update({f"n {it}": n for it, n in count.items()} | {f"MB {it}": n / 1e6 for it, n in size.items()} | {"seconds": seconds, "processor": processor})
    print("all:", {it: round(n) for it, n in sorted(total.items())}, flush=True)
    (OUT / "chain.json").write_text(json.dumps(rows))
    return now


def digests():
    folder = RATTLE / "bazel-bin/library"
    files = [it for it in folder.rglob("*") if it.suffix in (".contracts", ".theorem") and it.is_file()]
    return {str(it.relative_to(folder)): hashlib.sha256(it.read_bytes()).hexdigest() for it in files}


def kernels():
    """What it costs to check all of the library's files, and the logic's, in the kernels."""
    options = ["--@rules_rust//rust/toolchain/channel=nightly"]
    run("bazelisk", "build", "--noshow_progress", *options, "@antt_src//:antt-core")
    asked = run("bazelisk", "cquery", *options, "--output=files", "@antt_src//:antt-core", stdout=subprocess.PIPE).stdout.split()[0]
    root = Path(run("bazelisk", "info", "execution_root", stdout=subprocess.PIPE).stdout.strip())
    core = WORK / "antt-core"
    shutil.copy(root / asked, core)
    core.chmod(0o755)
    run("bazelisk", "build", "--noshow_progress", "--define", "checked=off", TARGET)
    made = RATTLE / "bazel-bin"
    logic = next(it.resolve() for it in made.glob("bazel/checked_linux_logic*") if it.is_dir())
    crates = ("core", "global", "os", "alloc", "access", "heap", "std")  # each after those that it uses
    contracts = [(made / f"library/{name}/{name}.contracts.cache").resolve() for name in crates]
    library = [(made / f"library/{name}/{name}.{step}.cache").resolve() for name in crates for step in ("contracts", "theorem")]
    run("bazelisk", "shutdown")
    # What both kernels share is the reading of the files, so it is `new` and `proved`, less `both`.
    failed = 0
    for title, folders in (("the logic", [logic]), ("the logic and all contracts", [logic, *contracts]), ("the logic and the library", [logic, *library])):
        for kernel in ("new", "proved", "both", "new"):
            words = [str(core), "--kernel", kernel, "-j", str(os.cpu_count()), "--step-limit", "400000000000", "--memory-limit", "256GiB"]
            words += ["--arena-nodes", "4000000000", "--allow-native-ext", "nat,char,string", "--allow-axioms", "Prim.Axiom.ac,Prim.Axiom.lem", "--hashes"]
            began, used = time.monotonic(), os.times()
            done = subprocess.run([*words, *map(str, folders)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", check=False)
            now = os.times()
            processor = now.children_user + now.children_system - used.children_user - used.children_system
            print(f"kernel {kernel}, {title}: {time.monotonic() - began:.1f} s, processor {processor:.1f} s, status {done.returncode}: {done.stderr[-400:]}", flush=True)
            failed |= done.returncode
    if failed:
        raise SystemExit("a kernel refused something")


def main():
    commits = sys.argv[1:]
    OUT.mkdir(exist_ok=True)
    WORK.mkdir(parents=True)
    before = {}
    for number, commit in enumerate(commits, 1):
        print(f"Stage {number}: {commit}", flush=True)
        real = compiler(commit)
        print(f"Bazel took {prove(real, 'yes'):.0f} s")
        before = compare(commit, before)
        shutil.rmtree(WORK / "kept", ignore_errors=True)
        (WORK / "new").rename(WORK / "kept")
    kept = digests()
    print(f"Stage {len(commits) + 1}: {commits[-1]} from nothing", flush=True)
    print(f"Bazel took {prove(real, 'no'):.0f} s")
    total = Counter()
    for line in (WORK / "steps").read_text().splitlines():
        key, _, began, ended, user, system = line.split()
        print(f"{key:34} {float(ended) - float(began):6.1f} s, processor {float(user) + float(system):6.1f} s")
        total += Counter(wall=float(ended) - float(began), processor=float(user) + float(system))
    print("all, from nothing:", dict(total), flush=True)
    clean = digests()
    print(f"{len(clean)} results, of which other than with kept files: {sorted(it for it in clean.keys() | kept.keys() if clean.get(it) != kept.get(it))}", flush=True)
    wrong = WORK / "wrong"
    print(wrong.read_text() if wrong.exists() else "No step refused with kept files.", flush=True)
    print(f"Stage {len(commits) + 2}: the kernels", flush=True)
    kernels()


main()
