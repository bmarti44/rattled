#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""One compiler with table.patch proves what trial 441 proved, and has to write the same files.

First compilers() shows that the base is that of trial 441: it builds 441's compiler B again and wants the same bytes. Then only
B proves the unpatched parent. For `core`, and for whatever differs, another compiler repeats a step just as Bazel started it.
Two more compilers stop before AnTT's check. They measure the time and do nothing else.
"""
import json
import os
import re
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

PINNED = {"known.json": "c66d14493076a0da0cccaa11114bd86004cde315c0e258b2201badfd52d9e835",
          "mixed-o3.patch": "526f396dd261b3da0d1b68da1777419ab4addb48ed4963a687686274c19d037e",
          "goals.patch": "3b9445ee11e19f4b7e522b26350e4e7c236e5ab9ae3d3687d6535bbae7c29c1c",
          "stating.patch": "34885e3d85de4f3bcdc15314c33b4b83799819e7d9ca07b7178f248aacb77474",
          "table.patch": "6c59a039eaad9f0a6882532f6a4706ae10a546a07694a27e56bcf51d66823801",
          "weak.patch": "21f08e50fba3bc8e0ecd2289dfa9f7dee821b02ea1bc5dcbe560b678e9d97483",
          "cut.patch": "15a04f4ec43cfae6a0d7900651a8a045c07f6af873d99c085e6a357b0c501e32"}
GOALS, PROVER, TERMS = (f"rattle/compiler/proving/{name}/" for name in ("goals", "prover", "proof-terms"))
CHANGED = {
    "mixed-o3.patch": [*(f".github/workflows/{name}.yml" for name in ("diff", "proofs", "speed")), "docs/BUILD_TIMES.md",
                       "rattle/bootstrap/steps.sh", "tools/ci/get-compiler", "tools/dev/test_ci.py"],
    "goals.patch": [GOALS+"src/plan.rt", *(GOALS+"src/plan/"+name+".rt" for name in ("hashed", "inherited", "offers", "opaque", "ranking"))],
    "stating.patch": [PROVER+"proofs/Answers/Theorem/Stating.antt", PROVER+"proofs/Invariants/Theorem/Stating.antt", PROVER+"src/theorem.rt",
                      PROVER+"src/theorem/stating.rt", "rattle/tests/prover/BUILD.bazel", "rattle/tests/prover/threads.sh"],
    "table.patch": [TERMS+"src/terms/levels.rt", TERMS+"src/terms/stored.rt"],
    "weak.patch": [TERMS+"src/terms/stored.rt"],
    "cut.patch": ["rattle/compiler/antt/src/project.rt"],
}
# Each compiler: the one that it is built on, the patch that it adds, and the lowest crate that this changes.
MADE = {"K": (None, None, None), "A": ("K", "stating.patch", "prover"), "B": ("A", "table.patch", "proof_terms"),
        "W": ("B", "weak.patch", "proof_terms"), "cutA": ("A", "cut.patch", "antt"), "cutB": ("B", "cut.patch", "antt")}
FULL, ONLY_FOR_TIME = ("K", "A", "B", "W"), ("cutA", "cutB")
AT_O3 = "base heap proof_terms statements types"
LIMIT = 170*60  # seconds for all stages together
TRIGGER = "rattle/" + audit.SIMPLE[2:].split(":")[0] + "/proofs/Answers/Ssa.antt"
VALID, INVALID = ("ssa-build-propose-requires known = " + end for end in ("grind usual", "known"))
WHERE = "proofs/Answers/Ssa.antt:129:36"
COMMON = [
    "--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432",
]
TEST_FLAGS = ["--nocache_test_results", "--runs_per_test=1", "--flaky_test_attempts=1",
              "--test_timeout=600,1800,10800,14400", "--test_output=errors"]
STAGES = ("futures", "all", "coreK", "typesW", *("time-"+label.split(":")[1] for label in audit.TARGETS), "reject", "controls")
MOST_BLAMED = 4  # steps that A repeats if files differ


def git(*args):
    return subprocess.check_output(["git", *args])


def patches(name):
    below, patch, _ = MADE[name]
    return [*patches(below), patch] if below else ["mixed-o3.patch", "goals.patch"]


def broken(data):
    """The proof with one wrong answer, which an earlier run had refused at WHERE."""
    lines = data.decode().split("\n")
    audit.need(lines.count(VALID) == 1 and INVALID not in lines, "ambiguous refusal")
    at = lines.index(VALID)
    audit.need(WHERE.endswith(f":{at+1}:{INVALID.rindex('known')+1}"), "the wrong answer isn't at the known place")
    lines[at] = INVALID
    return "\n".join(lines).encode()


def check():
    for name, digest in PINNED.items():
        audit.need(audit.file_hash(HERE / name) == digest, ("not the pinned file", name))
    for made in ("cutB", "W"):  # these two have all the patches
        with tempfile.TemporaryDirectory() as folder:
            # On the parent's files, since the trial has replaced one that mixed-o3.patch changes too.
            parent = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, "index")))
            subprocess.run(["git", "read-tree", "HEAD^"], env=parent, check=True)
            for name in patches(made):
                subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / name)], env=parent, check=True)
                rows = [row.split("\t")[2] for row in git("apply", "--numstat", str(HERE / name)).decode().splitlines()]
                audit.need(rows == CHANGED[name], ("the patch changes other files", name, rows))
    # compiler.sh has to name the same crates and options as the patched get-compiler does.
    added = [line[1:].strip() for line in (HERE / "mixed-o3.patch").read_text().splitlines() if line.startswith("+")]
    audit.need(f"stage 3 build/last --only '{AT_O3}' \"${{o3[@]}}\"" in added
               and "o3=(-O3 --profile compiler/cli/rattle/profile.txt)" in added
               and f"--only '{AT_O3}' -O3 --profile compiler/cli/rattle/profile.txt\n" in (HERE / "compiler.sh").read_text(),
               "compiler.sh doesn't build what mixed-o3.patch builds")
    audit.need(sum(audit.CUT in line for line in (HERE / "cut.patch").read_text().splitlines()) == 1, "cut.patch says something else")
    broken(git("show", "HEAD:"+TRIGGER))
    audit.need(set(audit.read(HERE / "limits.json")["expected_s"]) == {t.split(":")[1] for t in audit.TARGETS}, "limits for other theorems")
    print("\n".join(f"{name}: {' '.join(patches(name))}" for name in MADE))


def same_base(out, found):
    """What 441's hashes rest on. `found` is what this job has. If one is different, nothing is compared."""
    known = audit.read(HERE / "known.json")
    found = dict(found, inputs=(out / "inputs").read_text().split()[1:], ordinary=(out / "ordinary.sha256").read_text().splitlines())
    other = [name for name in ("inputs", "ordinary", "version", "build_id", "sources", "source_files", "compiler") if found[name] != known[name]]
    audit.need(not other, ("not the base of trial 441", other, {name: found[name] for name in other}))


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def compilers(pair):
    """K is 441's B to the byte. Each other compiler differs from the one below it in its own patch and the crates above that."""
    out = Path("times").resolve()
    builds = {"ordinary": Path("rattle/build"), **{name: pair / ("made-"+name) / "rattle/build" for name in MADE}}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in builds.items()}
    sources = {name: audit.manifest(pair / ("made-"+name)) for name in MADE}
    proved = audit.manifest(pair / "proved")
    crates = (builds["K"] / "crates").read_text()
    texts = {name: {(builds[arm] / name).read_text().strip() for arm in MADE} for name in ("version", "id")}
    audit.need(all(len(found) == 1 for found in texts.values()), ("different stamps", {k: sorted(v) for k, v in texts.items()}))
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()}, version=texts["version"].pop(), build_id=texts["id"].pop(),
                crates=len(crates.splitlines()), sources=audit.digest(proved), source_files=len(proved),
                usage={name: audit.usage(out / f"made-{name}.time") for name in MADE},
                changed={name: audit.different(parts[below], parts[name]) for name, (below, _, _) in MADE.items() if below})
    audit.write(out / "compilers.json", data)
    same_base(out, dict(data, compiler=data["compilers"]["K"]))
    generated = {name: audit.manifest(build / "compiler") for name, build in builds.items()}
    audit.need(all(found == generated["ordinary"] for found in generated.values()), "different generated sources")
    for name, (below, patch, lowest) in MADE.items():
        if not below:
            continue
        audit.need(audit.different(sources[below], sources[name]) == CHANGED[patch], ("the sources differ in other files", name))
        files = data["changed"][name]
        changed = {file.rsplit(".", 1)[0] for file in files if file != "rattle"}
        audit.need({lowest+".object", "rattle"} <= set(files) and changed <= above(crates, lowest), ("other crates changed", name, files))
    audit.need(len(set(data["compilers"].values())) == len(builds), "two of the compilers are the same")
    audit.need(audit.file_hash(pair / "proved/rattle/build/rattle") == data["compilers"]["B"], "the copy to prove has another compiler")
    print(json.dumps(data, indent=2, sort_keys=True))


def refusal(log):
    """What the compiler said of the wrong proof, from its first error to its count, without the time or the place of the copy."""
    said = log[log.index("error:"):log.index("found 1 error")]
    return re.sub(r"(?m)^( +--> )[^\n]*?(rattle/|)(compiler/)", r"\1\3", said)


def check_rejection(log):
    return bool(len(re.findall(r"(?m)^error:", log)) == 1 and re.search(r"(?m)^ +--> (?:[^\n]*/)?"+re.escape(WHERE)+r"$", log)
                and f"129 | {INVALID}\n" in log and "expected type " in log and "but this has type " in log
                and re.search(r"(?m)^found 1 error$", log) and not re.search(r"compiler bug|panicked at|another build of antt", log, re.I))


class Trial:
    def __init__(self, pair, out):
        self.pair, self.out, self.tree, self.base = pair, out, pair / "proved", pair / "base"
        made = audit.read(out / "compilers.json")
        self.expected, self.sources = made["compilers"], made["sources"]
        self.known = audit.read(HERE / "known.json")
        self.deadline = time.monotonic() + LIMIT

    def program(self, arm, purpose):
        """The compilers that stop before the check are for time alone, and the others for all else."""
        audit.need(arm in dict(time=ONLY_FOR_TIME, files=FULL)[purpose], (arm, "isn't for", purpose))
        file = self.pair / ("made-"+arm) / "rattle/build/stage3/rattle"
        audit.need(audit.file_hash(file) == self.expected[arm], ("not the compiler", arm))
        return file

    def bazel(self, tag, labels, expected=0):
        """Only B ever works for Bazel, so no other compiler's file is where a build could take it."""
        folder, testing = self.out / tag, tag == "controls"
        folder.mkdir()
        own = self.tree / "rattle/build/rattle"
        audit.need(audit.file_hash(own) == self.expected["B"], "wrong compiler for Bazel")
        antt = ["--//bazel:antt=//:build/antt"] if (self.tree / "rattle/build/antt").exists() else []
        told = self.pair / (tag+".events")
        command = ["/usr/bin/time", "-o", str(folder / "build.time"), "-f", "%e,%U,%S,%M,%x",
                   "bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={self.base}", "test" if testing else "build",
                   *COMMON, *antt, "--profile="+str(folder / "profile.gz"),
                   *([*TEST_FLAGS, "--build_event_json_file="+str(told)] if testing else
                     ["--output_groups=" + ("crate_theorem" if tag == "reject" else "own_proofs")])]
        audit.write(folder / "command.json", [*command, *labels])
        with (folder / "bazel.log").open("xb") as stream:
            code = audit.invoke([*command, *labels], self.tree, stream, self.deadline, None if testing else folder / "steps.json")
        if code != expected:
            print("\n".join((folder / "bazel.log").read_text(errors="replace").splitlines()[-25:]), file=sys.stderr)
        root = audit.output(self.tree, self.base)
        for file in (own, root / "rattle"):
            audit.need(audit.file_hash(file) == self.expected["B"], ("another compiler", str(file)))
        audit.need(code == expected, ("unexpected exit", code))
        audit.usage(folder / "build.time", code)
        return root, folder, told

    def again(self, arm, purpose, rows, made, folder):
        """Another compiler repeats a step as Bazel started it, in Bazel's folder, and writes to a new folder of ours."""
        folder.mkdir(parents=True)
        (folder / "step.cache").mkdir()  # Bazel also makes this one before the step
        args, env = audit.command_of(rows, made, self.program(arm, purpose), folder / "step")
        root = audit.output(self.tree, self.base)
        place = root.parents[2]
        audit.need(place.parent == self.base.resolve() / "execroot" and root == place / Path(rows[made]["args"][rows[made]["args"].index("--output")+1].partition("/bin/")[0]) / "bin",
                   ("not Bazel's folder", str(place)))
        with (folder / "log").open("xb") as stream:
            start = time.monotonic()
            # With this limit Linux writes no core, not even through a program of its own.
            child = subprocess.Popen(args, cwd=place, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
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
        return child.returncode, dict(wall_s=round(took, 3), cpu_s=round(used.ru_utime+used.ru_stime, 3), maxrss_kib=used.ru_maxrss)

    def files(self, arm, rows, made, folder):
        code, used = self.again(arm, "files", rows, made, folder)
        log = (folder / "log").read_text(errors="replace")
        if code:
            print("\n".join(log.splitlines()[-25:]), file=sys.stderr)
        audit.need(code == 0 and audit.CUT not in log, ("the step failed", arm, made, code))
        found = audit.step_files(folder, "step", made)
        shutil.rmtree(folder)
        return found, used

    def blame(self, rows, names):
        """Which patch made these files differ from 441's: A has only stating.patch in addition."""
        steps = sorted({audit.step_of(name) or name for name in names}, key=lambda it: (not it.endswith(".contracts"), it))
        said = {}
        for number, made in enumerate(steps[:MOST_BLAMED]):
            try:
                found, _ = self.files("A", rows, made, self.pair / f"blame-{number}")
                ours = {name: value for name, value in audit.grouped(found).items() if name in names}
                equal = bool(ours) and all(self.known["every"][name] == value for name, value in ours.items())
                said[made] = "table.patch did it: without it the files are those of 441" if equal else "stating.patch did it, or a step below"
            except (ValueError, OSError, KeyError) as error:
                said[made] = f"not found out: {error}"
        return said

    def futures(self, tag):
        self.bazel(tag, audit.FUTURES)

    def all(self, tag):
        labels = (*audit.KNOWN, audit.CORE)
        root, folder, _ = self.bazel(tag, labels)
        trace = audit.events(folder)
        for label in labels:
            audit.fresh(trace, "theorem", label)
        rows = {**audit.read(self.out / "futures/steps.json"), **audit.read(folder / "steps.json")}
        found = audit.against(audit.grouped(audit.every_file(root)), self.known["every"])
        if found["different"]:
            found["blame"] = self.blame(rows, found["different"])
        audit.write(folder / "compared.json", dict(found, files=self.known["files"]))

    def same_as_b(self, tag, arm, label):
        """The theorem step once more by another compiler, against what B made of the same input."""
        folder, made = self.out / tag, audit.stem(label) + ".theorem"
        folder.mkdir()
        found, used = self.files(arm, audit.read(self.out / "all/steps.json"), made, self.pair / tag)
        root = audit.output(self.tree, self.base)
        ours = audit.step_files((root / made).parent, Path(made).name, made)
        audit.need((root / made).stat().st_size > 0 and len(ours) > 1, "no theorem to compare with")
        said = dict(compared=len(ours), different=audit.different(ours, found), used=used)
        if said["different"] and arm == "K":
            between, _ = self.files("A", audit.read(self.out / "all/steps.json"), made, self.pair / (tag+"-A"))
            said["blame"] = [patch for patch, a, b in (("stating.patch", found, between), ("table.patch", between, ours)) if audit.different(a, b)]
        audit.write(folder / "compared.json", said)

    def coreK(self, tag):
        """K has neither stating.patch nor table.patch, so this covers both."""
        self.same_as_b(tag, "K", audit.CORE)

    def typesW(self, tag):
        self.same_as_b(tag, "W", audit.TYPES)

    def time(self, tag, label):
        """Each run ends in the panic of cut.patch. What little it wrote goes away at once, and it may be no theorem."""
        folder, rows, runs = self.out / tag, audit.read(self.out / "all/steps.json"), []
        folder.mkdir()
        for number, arm in enumerate("A" + audit.ORDER):  # the first one only brings the files into memory
            place = self.pair / f"{tag}-{number}"
            code, used = self.again("cut"+arm, "time", rows, audit.stem(label)+".theorem", place)
            log = (place / "log").read_text(errors="replace")
            shutil.copyfile(place / "log", folder / f"{number}-{arm}.log")
            audit.need(code != 0 and log.count(audit.CUT) == 1 and "antt-time-v1" not in log and "error:" not in log.replace(audit.CUT, ""),
                       ("it didn't stop where it should", number, code, log[-600:]))
            audit.need(sorted(path.name for path in place.iterdir()) == ["log", "step.cache"] and not any(path.is_file() for path in (place / "step.cache").rglob("*")),
                       ("a run for time left more than its log", number))
            shutil.rmtree(place)
            runs.append(dict(used, arm=arm))
            print(tag, number, arm, used, flush=True)
        audit.write(folder / "runs.json", runs[1:])

    def reject(self, tag):
        source = self.tree / TRIGGER
        good, root = source.read_bytes(), audit.output(self.tree, self.base)
        theorem = root / (audit.stem(audit.SIMPLE)+".theorem")
        audit.need(theorem.exists(), "no right theorem before the wrong one")
        try:
            source.write_bytes(broken(good))
            _, folder, _ = self.bazel(tag, [audit.SIMPLE], expected=1)
        finally:
            source.write_bytes(good)
        log = (folder / "bazel.log").read_text(errors="replace")
        audit.need(not theorem.exists(), "invalid proof published")
        audit.fresh(audit.events(folder), "theorem", audit.SIMPLE)
        audit.need(check_rejection(log), "wrong rejection diagnostic")
        (folder / "refused").write_text(refusal(log))
        audit.need(refusal(log) == self.known["refusal"], "it refused the wrong proof in other words than 441's compiler")

    def controls(self, tag):
        _, folder, told = self.bazel(tag, audit.CONTROLS)
        with told.open() as opened:
            results = [event for event in map(json.loads, opened) if "testSummary" in event or "testResult" in event]
        audit.write(folder / "tests.json", results)
        audit.controls(results, audit.CONTROLS)

    def run(self):
        """A stage that fails doesn't stop the later ones. Each checks for itself what it needs."""
        state = {}
        for tag in STAGES:
            print(time.strftime("%H:%M:%S"), tag, flush=True)
            try:
                if time.monotonic() > self.deadline:
                    raise audit.Late("not started, since the time was over")
                if tag.startswith("time-"):
                    self.time(tag, audit.one((label for label in audit.TARGETS if tag == "time-"+label.split(":")[1]), tag))
                else:
                    getattr(self, tag)(tag)
                audit.need(audit.digest(audit.manifest(self.tree)) == self.sources, "changed sources")
                state[tag] = "passed"
            except (audit.Late, OSError, ValueError, KeyError) as error:
                state[tag] = f"{type(error).__name__}: {error}"
                print(tag, "failed.", state[tag], file=sys.stderr, flush=True)
            audit.write(self.out / "stages.json", state)
            print(f"{shutil.disk_usage(self.pair).free/2**30:.1f} GiB free after {tag}", flush=True)
        return all(value == "passed" for value in state.values())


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
        audit.write(out / "flags.json", {"common": COMMON, "test": TEST_FLAGS, "limit_s": LIMIT})
        sys.exit(0 if Trial(Path(words[1]).resolve(), out).run() else 1)


if __name__ == "__main__":
    main()
