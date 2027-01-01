# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Runs theorem steps without Bazel, on two small crates: with one, two and eight threads, and with two errors in one crate.

Eight are asked for, and a step takes no more than the machine has processors. So on a runner with four that means four.
"""
import hashlib
import os
import re
import shlex
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
THREADS = HERE.parent / "rattle/tests/prover/threads.sh"  # the change's own test, as it is
FIRST, SECOND = "fails_first_late", "fails_second"


def words_of(script):
    """The program of a logic_test, with what it gets: the environment's part, the program, and each library's folder."""
    words = shlex.split(script.read_text().splitlines()[1])
    if words[:2] != ["exec", "env"] or words[-1] != "$@":
        raise ValueError(("another form of test", str(script)))
    words = words[2:-1]
    count = next(i for i, word in enumerate(words) if "=" not in word)
    env = dict(word.split("=", 1) for word in words[:count])
    program, cache, *libraries = words[count:]
    if not program.endswith(".sh") or cache != "$TEST_TMPDIR/cache" or {"RATTLE", "CHECKED_LOGIC", "LOGIC_HASHES"} != env.keys():
        raise ValueError(("another form of test", words))
    return env, libraries


def files(folder):
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.rglob("*")) if f.is_file()}


def run(script, compilers, expected, scratch):
    env, libraries = words_of(script)
    below = Path(str(script) + ".runfiles") / "_main"
    if not (below / env["LOGIC_HASHES"]).is_file() or not (below / env["CHECKED_LOGIC"]).is_dir():
        raise ValueError(("Bazel hasn't laid out the test's files", str(below)))
    scratch.mkdir()
    for name, file in compilers.items():
        if hashlib.sha256(file.read_bytes()).hexdigest() != expected[name]:
            raise ValueError(("another compiler", name))

    def start(name, program, folder, *more):
        words = dict(env, RATTLE=str(compilers[name]), PATH=os.environ["PATH"], HOME=str(scratch), LC_ALL="C", LANGUAGE="")
        done = subprocess.run(["bash", str(program), str(scratch / folder), *libraries, *more], cwd=below, env=words,
                              capture_output=True, text=True, timeout=600)
        # stages.patch says when a stage begins, which is different each time.
        text = "\n".join(line for line in (done.stdout + done.stderr).splitlines() if not line.startswith("rattled-stage-v1 "))
        (scratch / (folder + ".said")).write_text(text)
        return done.returncode, text.replace(str(scratch / folder), "FOLDER")

    wrote, said, holds = {}, {}, {}
    for name in "ABF":
        status, text = start(name, THREADS, "threads-"+name)
        said["threads-"+name] = [status, text[-1500:]]
        wrote[name] = {n: files(scratch / f"threads-{name}" / n) for n in "128" if (scratch / f"threads-{name}" / n).exists()}
    size = {name: [len(found) for found in wrote[name].values()] for name in wrote}
    one = wrote["A"].get("1")
    holds["the base's compiler and the change's pass the test with one, two and eight threads"] = said["threads-A"][0] == said["threads-B"][0] == 0
    holds["all six wrote the same files"] = bool(one) and len(one) > 1 and all(wrote[name].get(n) == one for name in "AB" for n in "128")
    holds["with the results in the wrong order the test fails for the goals' order"] = (
        said["threads-F"][0] == 1 and "the goals are in another order:" in said["threads-F"][1])
    holds["and its files differ"] = bool(wrote["F"].get("8")) and wrote["F"]["8"] != one
    told = {}
    for name, threads in (("X", 1), ("X", 8), ("Y", 1), ("Y", 2), ("Y", 8), ("F", 8)):
        status, text = start(name, HERE / "two.sh", f"two-{name}-{threads}", str(threads))
        told[name, threads] = (status, text)
        said[f"two-{name}-{threads}"] = [status, text[-1500:]]
    right = told["X", 1]
    names = {key: re.findall(rf"{FIRST}|{SECOND}", text) for key, (_, text) in told.items()}
    holds["the base's compiler tells the first error only"] = right[0] == 1 and FIRST in names["X", 1] and SECOND not in names["X", 1]
    holds["the change's tells it in the same words with each number of threads"] = all(
        told[key] == right for key in (("X", 8), ("Y", 1), ("Y", 2), ("Y", 8)))
    holds["with the results in the wrong order it would be the second"] = told["F", 8][0] == 1 and SECOND in names["F", 8] and FIRST not in names["F", 8]
    holds["an error leaves no theorem"] = not any("theorem" in file for name, threads in told for file in files(scratch / f"two-{name}-{threads}"))
    return dict(holds=holds, said=said, files=size)
