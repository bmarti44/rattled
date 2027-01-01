# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only for a trial. Plants faults in the test that runs a program before its verdict, and compares early programs with proved ones."""

import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
sys.path.insert(0, str(ROOT / "tools/ci"))
import kept_proofs
import tests

# So it takes the library's proofs as a part of a full run does.
SHARED = ["--define=checked=run", tests.shared()]
FOLDER = "tests/programs/planted_early"
HOPED = {  # whether the test passes, and whether the script ended well before it
    "good_test": ("PASSED", True),
    "another_program_test": ("FAILED", True),
    "no_verdict_test": ("NOT BUILT", True),
    "red_script_test": ("NOT BUILT", False),
    "nothing_handed_on_test": ("NOT BUILT", False),
    "kept_archive_test": ("FAILED", True),
}
# Small programs of each kind, with all their levels. Those of a folder are all that it has.
PROGRAMS = ["bare", "cat", "cp", "counter", "ended", "forks", "hello", "levels", "macros", "mutex", "reports", "writers", "vec"]
bad = []


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bazel(verb, *words, **how):
    more = [] if verb == "query" else ["--keep_going", "--noshow_progress", *SHARED, *kept_proofs.marking(RATTLE)]
    return subprocess.run(["bazelisk", verb, *more, *words], cwd=RATTLE, text=True, **how)


def planted():
    labels = [f"//{FOLDER}:{name}" for name in HOPED]
    ended = subprocess.run([ROOT / "tools/ci/tests.py", "1", "1", "--cache_test_results=no", *SHARED, *labels], cwd=ROOT).returncode
    print("tests.py ended with", ended)
    if not ended:
        bad.append("tests.py is green")
    found = json.loads((ROOT / "results-1-of-1.json").read_text())
    for name, (status, ran) in HOPED.items():
        file = RATTLE / "bazel-bin" / FOLDER / f"{name}.ran"
        its = found[f"//{FOLDER}:{name}"]
        print(name, its["status"], "the script handed on", sha(file)[:16] if file.exists() else None, its.get("log"))
        if (its["status"] if its["status"] in ("PASSED", "FAILED", "BUILT") else "NOT BUILT", file.exists()) != (status, ran):
            bad.append(f"{name}: {its['status']}, expected {status}, and {'a' if file.exists() else 'no'} file")
    print(json.dumps({key: it for key, it in found.items() if not key.startswith("//")}, indent=1)[:6000])
    own, older = RATTLE / "bazel-bin" / FOLDER / "proved", RATTLE / "bazel-bin" / FOLDER / "older"
    if sha(older.with_name("kept_archive_test.ran")) != sha(older) or sha(older) == sha(own):
        bad.append("kept_archive_test didn't run the older program")


def stale():
    """The early step gets its result from Bazel's cache, and it is the one of an older source. Bazel doesn't notice that."""
    cache = Path(os.environ["RUNNER_TEMP"], "cache")
    label, here = f"//{FOLDER}:stale_cache_test", RATTLE / "bazel-bin" / FOLDER
    source, ran, program = RATTLE / FOLDER / "src/aged.rt", here / "stale_cache_test.ran", here / "aged"

    def entries():
        return {it for it in (cache / "ac").rglob("*") if it.is_file() and b"stale_cache_test.ran" in it.read_bytes()}

    def built(what):
        status = bazel("build", f"--disk_cache={cache}", label).returncode
        print(what, "built with", status, "ran", sha(ran)[:16], "proved", sha(program)[:16], flush=True)
        if status or sha(ran) != sha(program):
            bad.append(f"stale_cache_test: {what} isn't right before the fault is planted")
        return sha(program)

    old = built("the older source")
    before = entries()
    source.write_text(source.read_text(encoding="utf-8").replace("201", "200"), encoding="utf-8")
    new = built("the newer source")
    added = entries() - before
    if len(before) != 1 or len(added) != 1 or old == new:
        bad.append(f"stale_cache_test: {len(before)} and {len(added)} entries, so there is no fault to plant")
        return
    entry = added.pop()
    entry.chmod(0o644)
    entry.write_bytes(before.pop().read_bytes())
    ran.unlink()
    command = [ROOT / "tools/ci/tests.py", "1", "1", "--cache_test_results=no", f"--disk_cache={cache}", *SHARED, label]
    ended = subprocess.run(command, cwd=ROOT).returncode
    status = json.loads((ROOT / "results-1-of-1.json").read_text())[label]["status"]
    print("stale_cache_test", status, "tests.py ended with", ended, "ran", sha(ran)[:16], "proved", sha(program)[:16])
    if (sha(ran), sha(program)) != (old, new):
        bad.append("stale_cache_test: the old result didn't come from the cache, so the fault wasn't planted")
    if status != "FAILED" or not ended:
        bad.append(f"stale_cache_test: {status}, expected FAILED")


def compared():
    """`compile_early` writes TEST.early, and the verdict's file has the program's name."""
    words = ["query", "--output=label", " + ".join(f"kind('_run_test rule', //tests/programs/{name}/...)" for name in PROGRAMS)]
    labels = [it for it in bazel(*words, capture_output=True).stdout.split() if it.endswith("_test")]
    programs = [it.removesuffix("_test") for it in labels]
    print(len(labels), "programs")
    bazel("build", "--define=programs=early", *labels)
    early = {}
    for label in labels:
        file = RATTLE / "bazel-bin" / f"{label.removeprefix('//').replace(':', '/')}.early"
        if file.exists():
            early[label.removesuffix("_test")] = sha(file)
    bazel("build", *programs)
    same = 0
    for label in programs:
        file = RATTLE / "bazel-bin" / label.removeprefix("//").replace(":", "/")
        proved = sha(file) if file.exists() else None
        alike = proved is not None and proved == early.get(label)
        same += alike
        if not alike:
            print("DIFFERS" if proved and label in early else "MISSING", label, early.get(label), proved)
    print(f"{same} of {len(programs)} early programs have the bytes of the proved ones")


def real():
    """The program with which the compiler's test of itself begins, and that test's script alone on this machine."""
    began = time.monotonic()
    name, folder = "compiles_itself_test", RATTLE / "bazel-bin/compiler/cli/verified/tests"
    if bazel("build", "--nobuild", f"//compiler/cli/verified/tests:{name}").returncode:
        bad.append("Bazel can't analyse the test")
    if bazel("build", f"--profile={ROOT / 'profile-real.gz'}", f"//compiler/cli/verified/tests:{name}_early").returncode:
        bad.append("the early program wasn't compiled")
        return
    program = folder / f"{name}_early.early"
    print(f"compiled in {time.monotonic() - began:.0f} s: {program.stat().st_size} bytes, {sha(program)}", flush=True)
    script, ran = folder / f"{name}_early.sh", ROOT / "ran"
    command = ["/usr/bin/time", "-v", "nice", script, ran]
    if subprocess.run(command, cwd=Path(f"{script}.runfiles/_main"), timeout=2400).returncode:
        bad.append("the compiler's script failed")
    elif sha(ran) != sha(program):
        bad.append("the script handed on another program")
    events = json.loads(gzip.decompress((ROOT / "profile-real.gz").read_bytes()))["traceEvents"]
    for it in sorted((it for it in events if it.get("cat") == "action processing" and "dur" in it), key=lambda it: -it["dur"])[:8]:
        print(f"{it['dur'] / 1e6:7.1f} s from {it['ts'] / 1e6:6.1f}  {it['name'][:110]}")


planted()
stale()
compared()
real()
print("\n".join(bad) or "every planted fault was red, and the good cases green")
sys.exit(bool(bad))
