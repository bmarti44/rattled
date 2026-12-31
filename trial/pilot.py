#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How long two theorem steps take up to AnTT's check, without and with table.patch.

Trial 446 showed that both compilers write the same files. This job builds them on the same base, each with a stop right before
the check, and measures only that. First it tries the stop on a small crate, where a compiler without it has to go on.
"""
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit  # noqa: E402

PINNED = {"from446.json": "87aa90a3e1f5aa6f1ca3555f496bc6920a0a9b1e178260d5b6a0cbb4a86762df",
          "mixed-o3.patch": "526f396dd261b3da0d1b68da1777419ab4addb48ed4963a687686274c19d037e",
          "goals.patch": "3b9445ee11e19f4b7e522b26350e4e7c236e5ab9ae3d3687d6535bbae7c29c1c",
          "stating.patch": "34885e3d85de4f3bcdc15314c33b4b83799819e7d9ca07b7178f248aacb77474",
          "table.patch": "6c59a039eaad9f0a6882532f6a4706ae10a546a07694a27e56bcf51d66823801",
          "cut.patch": "7dd96bcd5eaad8fd1509e5a22b037b8b56e73247d1e355d149b888ec36e75274"}
BELOW = ["mixed-o3.patch", "goals.patch", "stating.patch"]
MADE = {"B": [*BELOW, "table.patch"],  # B of trial 446. It makes the inputs, and shows that the small step passes without a stop
        "cutA": [*BELOW, "cut.patch"], "cutB": [*BELOW, "table.patch", "cut.patch"]}
# Between two compilers: the patch, the lowest crate that it changes, and its files.
STEPS = {("cutA", "cutB"): ("proof_terms", ["rattle/compiler/proving/proof-terms/src/terms/levels.rt", "rattle/compiler/proving/proof-terms/src/terms/stored.rt"]),
         ("B", "cutB"): ("antt", ["rattle/compiler/antt/src/project.rt"])}
AT_O3 = "base heap proof_terms statements types"
LIMIT = 45*60  # seconds for all stages together
STAGES = ("small", "inputs", *("time-"+label.split(":")[1] for label in audit.TARGETS))
BUILD = """load(":reads.bzl", "read_by_theorems")
read_by_theorems(name = "small", crates = ["%s"])
read_by_theorems(name = "inputs", crates = ["%s", "%s"])
""" % (audit.SMALL, *audit.TARGETS)
FLAGS = [
    "--jobs=4", "--define=checked=off", "--define=proof_times=on", "--check_visibility=false",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--show_result=0", "--experimental_ui_max_stdouterr_bytes=33554432",
]


def git(*args):
    return subprocess.check_output(["git", *args])


def check():
    for name, digest in PINNED.items():
        audit.need(audit.file_hash(HERE / name) == digest, ("not the pinned file", name))
    with tempfile.TemporaryDirectory() as folder:
        # On the parent's files, since the trial has replaced one that mixed-o3.patch changes too.
        parent = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, "index")))
        subprocess.run(["git", "read-tree", "HEAD^"], env=parent, check=True)
        for name in MADE["cutB"]:
            subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / name)], env=parent, check=True)
    # compiler.sh has to name the same crates and options as the patched get-compiler does.
    added = [line[1:].strip() for line in (HERE / "mixed-o3.patch").read_text().splitlines() if line.startswith("+")]
    audit.need(f"stage 3 build/last --only '{AT_O3}' \"${{o3[@]}}\"" in added
               and "o3=(-O3 --profile compiler/cli/rattle/profile.txt)" in added
               and f"--only '{AT_O3}' -O3 --profile compiler/cli/rattle/profile.txt\n" in (HERE / "compiler.sh").read_text(),
               "compiler.sh doesn't build what mixed-o3.patch builds")
    added = "\n".join(line[1:] for line in (HERE / "cut.patch").read_text().splitlines() if line.startswith("+"))
    audit.need(added.count(json.dumps(audit.CUT)) == 1 and added.count(f"exit({audit.STOPPED})") == 1, "cut.patch says or gives something else")
    audit.need(set(audit.read(HERE / "limits.json")["expected_percent"]) == {t.split(":")[1] for t in audit.TARGETS}, "limits for other theorems")
    audit.need(set(audit.read(HERE / "from446.json")["steps"]) == {audit.stem(t)+".theorem" for t in (*audit.TARGETS, audit.SMALL)}, "other steps")
    print("\n".join(f"{name}: {' '.join(patches)}" for name, patches in MADE.items()))


def same_base(out, found):
    """What 446 showed counts here only if this job has its base and its compiler B, to the byte."""
    known = audit.read(HERE / "from446.json")
    found = dict(found, inputs=(out / "inputs").read_text().split()[1:], ordinary=(out / "ordinary.sha256").read_text().splitlines())
    other = [name for name in ("inputs", "ordinary", "version", "build_id", "sources", "source_files", "B") if found[name] != known[name]]
    audit.need(not other, ("not the base of trial 446", other, {name: found[name] for name in other}))


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def add_package(tree):
    """The two targets that ask Bazel for what the theorem steps read."""
    folder = tree / "rattle/trial_inputs"
    folder.mkdir()
    (folder / "BUILD.bazel").write_text(BUILD)
    shutil.copyfile(HERE / "reads.bzl", folder / "reads.bzl")


def compilers(pair):
    out = Path("times").resolve()
    builds = {name: pair / ("made-"+name) / "rattle/build" for name in MADE}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in builds.items()}
    sources = {name: audit.manifest(pair / ("made-"+name)) for name in MADE}
    proved = audit.manifest(pair / "proved")
    crates = (builds["B"] / "crates").read_text()
    texts = {name: {(build / name).read_text().strip() for build in builds.values()} for name in ("version", "id")}
    audit.need(all(len(found) == 1 for found in texts.values()), ("different stamps", {k: sorted(v) for k, v in texts.items()}))
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()}, version=texts["version"].pop(), build_id=texts["id"].pop(),
                sources=audit.digest(proved), source_files=len(proved),
                changed={f"{a} to {b}": audit.different(parts[a], parts[b]) for a, b in STEPS})
    audit.write(out / "compilers.json", data)
    same_base(out, dict(data, B=data["compilers"]["B"]))
    for (a, b), (lowest, files) in STEPS.items():
        audit.need(audit.different(sources[a], sources[b]) == files, ("the sources differ in other files", a, b))
        changed = data["changed"][f"{a} to {b}"]
        audit.need({lowest+".object", "rattle"} <= set(changed), ("the patch isn't in it", a, b))
        audit.need({file.rsplit(".", 1)[0] for file in changed if file != "rattle"} <= above(crates, lowest), ("other crates changed", a, b, changed))
    audit.need(audit.file_hash(pair / "proved/rattle/build/rattle") == data["compilers"]["B"], "the copy to prove has another compiler")
    add_package(pair / "proved")  # only now, since its files aren't the parent's
    print(json.dumps(data, indent=2, sort_keys=True))


class Trial:
    def __init__(self, pair, out):
        self.pair, self.out, self.tree, self.base = pair, out, pair / "proved", pair / "base"
        self.expected = audit.read(out / "compilers.json")["compilers"]
        self.steps = audit.read(HERE / "from446.json")["steps"]
        self.deadline = time.monotonic() + LIMIT

    def command(self, name, *more):
        antt = ["--//bazel:antt=//:build/antt"] if (self.tree / "rattle/build/antt").exists() else []
        return ["bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={self.base}", "build", *FLAGS, *antt, *more, "//trial_inputs:"+name]

    def bazel(self, name):
        """Compiler B makes the inputs. No theorem step starts, since nothing asks for one."""
        audit.need(audit.file_hash(self.tree / "rattle/build/rattle") == self.expected["B"], "wrong compiler for Bazel")
        command = self.command(name, "--profile="+str(self.out / (name+".profile.gz")))
        with (self.out / (name+".log")).open("xb") as stream:
            child = subprocess.Popen(command, cwd=self.tree / "rattle", stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = child.wait(timeout=max(1, self.deadline-time.monotonic()))
            except subprocess.TimeoutExpired:
                audit.stop(child)
                raise audit.Late("stopped at the time limit") from None
        if code:
            print("\n".join((self.out / (name+".log")).read_text(errors="replace").splitlines()[-25:]), file=sys.stderr)
        audit.need(code == 0, ("Bazel failed", code))
        self.place = self.base.resolve() / "execroot/_main"
        audit.need(not list((self.place / "bazel-out").glob("*/bin/*/**/*.theorem")), "Bazel proved a theorem, which nobody asked for")

    def ready(self, label):
        """All that the step names has to be there. Reading it once brings it into memory, so that no run waits for the disk."""
        step = self.steps[audit.stem(label)+".theorem"]
        missing = [name for name in audit.inputs_of(step) if not (self.place / name).exists()]
        audit.need(not missing, ("missing inputs", label, missing[:6], len(missing)))
        files = [self.program(arm) for arm in MADE]
        for name in audit.inputs_of(step):
            path = self.place / name
            files += [file for file in path.rglob("*") if file.is_file()] if path.is_dir() else [path]
        return sum(len(file.read_bytes()) for file in files)

    def program(self, arm):
        return self.pair / ("made-"+arm) / "rattle/build/stage3/rattle"

    def step(self, arm, label, place):
        """One theorem step in a new folder, in Bazel's own. What it writes goes away with the folder, and is never used."""
        audit.need(audit.file_hash(self.program(arm)) == self.expected[arm], ("not the compiler", arm))
        place.mkdir()
        (place / "step.cache").mkdir()  # Bazel makes this one before the step
        args, env = audit.command_of(self.steps[audit.stem(label)+".theorem"], self.program(arm), place / "step")
        with (place / "log").open("xb") as stream:
            start = time.monotonic()
            # With this limit Linux writes no core, not even through a program of its own.
            child = subprocess.Popen(args, cwd=self.place, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
                                     preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (1, 1)))
            while True:
                pid, status, used = os.wait4(child.pid, os.WNOHANG)
                if pid:
                    took = time.monotonic() - start
                    child.returncode = os.waitstatus_to_exitcode(status)
                    break
                if time.monotonic() > self.deadline:
                    audit.stop(child)
                    raise audit.Late("stopped at the time limit")
                time.sleep(0.02)
        log, crate = (place / "log").read_text(errors="replace"), label.split(":")[1]
        shutil.copyfile(place / "log", self.out / f"{place.name}-{arm}.log")
        if child.returncode < 0:  # Where a signal ended it, only the kernel can say.
            subprocess.run("sudo -n dmesg | tail -n 5", shell=True, stdin=subprocess.DEVNULL, check=False)
        if arm == "B":
            audit.finished(child.returncode, log, crate)
            audit.need((place / "step").stat().st_size > 0, "the whole step wrote no theorem")
            before = 0
        else:
            before = audit.stopped(child.returncode, log, crate)
            left = [str(path.relative_to(place)) for path in place.rglob("*") if path.is_file()]
            audit.need(left == ["log"], ("a run for time left more than its log", left[:6]))
        shutil.rmtree(place)
        return dict(arm=arm, wall_s=round(took, 3), cpu_s=round(used.ru_utime+used.ru_stime, 3), maxrss_kib=used.ru_maxrss, before_generating_s=round(before, 3))

    def small(self, tag):
        """The stop has to come where the check begins: the whole step says so, and both others end there. It costs seconds."""
        self.bazel(tag)
        self.ready(audit.SMALL)
        for arm in MADE:
            print(tag, self.step(arm, audit.SMALL, self.pair / f"{tag}-{arm}"), flush=True)
        # Then it is timed as the theorems are later, so that a fault in that shows here too. These numbers say nothing of the patch.
        self.time(tag+"-time", audit.SMALL)
        audit.judged(self.out / (tag+"-time") / "runs.json")

    def inputs(self, tag):
        self.bazel(tag)
        for label in audit.TARGETS:
            print(tag, label, self.ready(label), "bytes", flush=True)

    def time(self, tag, label):
        folder, runs = self.out / tag, []
        folder.mkdir()
        self.ready(label)
        # The very first run of the two theorems doesn't count: it has the machine give this job its memory.
        order = ("a" if label == audit.TARGETS[0] else "") + audit.ORDER
        for number, arm in enumerate(order):
            run = self.step("cut"+arm.upper(), label, self.pair / f"{tag}-{number}")
            print(tag, number, "not counted" if arm == "a" else "", run, flush=True)
            if arm != "a":
                runs.append(dict(run, arm=arm))
        audit.write(folder / "runs.json", runs)

    def run(self):
        """The time of one theorem says something without the other. If the stop or the inputs fail, nothing else starts."""
        state = {}
        for tag in STAGES:
            print(time.strftime("%H:%M:%S"), tag, flush=True)
            try:
                if tag.startswith("time-"):
                    self.time(tag, audit.one((label for label in audit.TARGETS if tag == "time-"+label.split(":")[1]), tag))
                else:
                    getattr(self, tag)(tag)
                state[tag] = "passed"
            except (audit.Late, OSError, ValueError, KeyError) as error:
                state[tag] = f"{type(error).__name__}: {error}"
                print(tag, "failed.", state[tag], file=sys.stderr, flush=True)
            audit.write(self.out / "stages.json", state)
            if state[tag] != "passed" and tag in ("small", "inputs"):
                break
        return len(state) == len(STAGES) and set(state.values()) == {"passed"}


def main():
    out = Path("times").resolve()
    words = sys.argv[1:]
    if words == ["check"]:
        check()
    elif len(words) == 2 and words[0] == "compilers":
        compilers(Path(words[1]))
    elif words == ["report"]:
        result = audit.report(out, STAGES)
        for name in ("inputs", "image", "ordinary.time"):
            result[name] = (out / name).read_text().splitlines()
        result["compilers"] = audit.read(out / "compilers.json")
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        sys.exit(1 if result["problems"] else 0)
    else:
        audit.need(len(words) == 2 and words[0] == "run" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled"
                   and os.environ.get("GITHUB_ACTIONS") == "true", "disposable runner of this repository only")
        sys.exit(0 if Trial(Path(words[1]).resolve(), out).run() else 1)


if __name__ == "__main__":
    main()
