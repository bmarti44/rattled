#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Does a test notice a fault where the change lists the uses of a function in a cycle with an inherited default?

Two trials before this one (runs 53131495672 and 53140376937) compared the files of crates that prove, and no fault in that
branch changed any. It can't: the compiler refuses a total function and an inherited default that need each other, and writes
no proof. The repository has a case for that refusal, `total_default` in proof-terms/tests/unsupported/bounds. Here its test,
`unsupported_test`, runs with the base's compiler (A), with the change (B), and with the change and a planted fault each.

The rule, fixed before the run: the test passes with A and B, and fails for at least one of the faults because that case lacks
its error. Each compiler has a copy of the base of its own to prove, and a Bazel output folder of its own.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit  # noqa: E402

GOALS = "rattle/compiler/proving/goals/src/"
CHANGED = [GOALS+"plan.rt", *(GOALS+"plan/"+name+".rt" for name in ("hashed", "inherited", "offers", "opaque", "ranking"))]
# Each fault is only in the list without terms. The first of a branch loses what the branch adds, and the second gets it wrong.
FAULTS = {"inherited-lost": "inherited", "inherited-uncalled": "inherited"}
# The base's compiler as an earlier run built it. A has to be the same, byte for byte.
ORDINARY = (HERE / "ordinary").read_text().strip()
LIMIT = 50*60  # seconds for all runs of a job together
COMMON = [
    "--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432",
]
TEST = "//compiler/proving/proof-terms/tests/unsupported:unsupported_test"
CASE = "rattle/compiler/proving/proof-terms/tests/unsupported/bounds/src/lib.rt"
STAGES = {"branches": {"refusal-"+arm: (arm, [TEST]) for arm in ("A", "B", *FAULTS)}}
ARMS = {"branches": ["A", "B", *FAULTS]}


def git(*args):
    return subprocess.check_output(["git", *args])


def check():
    changed = git("diff", "--name-only", "--no-renames", "HEAD^^", "HEAD^").decode().split()
    audit.need(changed == CHANGED, ("the change is in other files", changed))
    with tempfile.TemporaryDirectory() as folder:
        for name, file in FAULTS.items():
            patch, file = f"fault-{name}.patch", f"{GOALS}plan/{file}.rt"
            index = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, name)))
            subprocess.run(["git", "read-tree", "HEAD^"], env=index, check=True)
            subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / patch)], env=index, check=True)
            rows = [row.split("\t")[2] for row in git("apply", "--numstat", str(HERE / patch)).decode().splitlines()]
            audit.need(rows == [file], ("the fault is in other files", name, rows))
    limits = audit.read(HERE / "limits.json")
    audit.need(set(limits["expected_generation_share"]) == {t.split(":")[1] for t in audit.TARGETS}, "limits for other theorems")
    audit.need({name.split("-")[0] for name in FAULTS} == set(audit.WITNESS), "a branch without a fault or without crates")


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def compilers(pair, work):
    """The change is all that differs between A and B, and its fault is all that each other one adds to B."""
    out = Path("times")
    made = {name: pair / ("made-"+name) / "rattle/build" for name in ARMS[work]}
    made = {name: build for name, build in made.items() if name in ("A", "B") or (build / "id").exists()}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in made.items()}
    sources = {name: audit.manifest(pair / name) for name in [*made, *("made-"+name for name in made)]}
    generated = {name: audit.manifest(build / "compiler") for name, build in made.items()}
    crates = (made["A"] / "crates").read_text()
    differ = audit.different(parts["A"], parts["B"])
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()},
                bytes={name: (build / "stage3/rattle").stat().st_size for name, build in made.items()},
                version=(made["A"] / "version").read_text().strip(), build_id=(made["A"] / "id").read_text().strip(),
                crates=len(crates.splitlines()), changed=differ,
                sources=hashlib.sha256(json.dumps(sources["A"], sort_keys=True).encode()).hexdigest(), source_files=len(sources["A"]),
                usage={name: audit.usage(out / f"made-{name}.time") for name in made})
    audit.write(out / "compilers.json", data)
    audit.need(all(sources[name] == sources["A"] for name in made), "the copies to prove differ")
    audit.need(audit.different(sources["made-A"], sources["made-B"]) == CHANGED, "the compilers' sources differ in other files")
    for name in made.keys() & FAULTS.keys():
        audit.need(audit.different(sources["made-B"], sources["made-"+name]) == [f"{GOALS}plan/{FAULTS[name]}.rt"], ("more than the fault differs", name))
    proved = {name: digest for name, digest in sources["made-A"].items() if name.split("/")[0] in ("rattle", "antt", "x86-model")}
    audit.need(proved == sources["A"], "A was built from other sources than those to prove")
    audit.need(all(found == generated["A"] for found in generated.values()), "different generated sources")
    audit.need(data["compilers"]["A"] == ORDINARY, "the base's compiler isn't the one that an earlier run built from the same")
    audit.need("goals.object" in differ and "rattle" in differ and
               {name.rsplit(".", 1)[0] for name in differ if name != "rattle"} <= above(crates, "goals"),
               "the change reaches a crate that doesn't use it")
    audit.need(len(set(data["compilers"].values())) == len(made), "two of the compilers are the same")
    for name in ("version", "id"):
        texts = [(build / name).read_text() for build in made.values()]
        audit.need(texts[0].strip() and len(texts[0].splitlines()) == 1 and len(set(texts)) == 1, ("different", name))
    for arm in made:
        audit.need(audit.file_hash(pair / arm / "rattle/build/rattle") == data["compilers"][arm], ("wrong compiler in", arm))
    print(json.dumps(data, indent=2, sort_keys=True))


def case_at(tree):
    """Where the test says that the case is: its first comment."""
    lines = (tree / CASE).read_text().splitlines()
    at = audit.one((n for n, line in enumerate(lines) if line == "pub mod total_default {"), "the case")
    audit.need(lines[at-2].startswith("// Limit: ") and lines[at-1] == "// Error: an inherited default that need each other", "another case")
    return f"bounds/src/lib.rt:{at-1}"


class Pair:
    def __init__(self, pair, out, work):
        self.pair, self.out, self.work = pair, out, work
        made = audit.read(out / "compilers.json")
        self.expected, self.sources = made["compilers"], made["sources"]
        self.deadline = time.monotonic() + LIMIT

    def tree(self, arm):
        return self.pair / arm

    def base(self, arm):
        return self.pair / ("base-"+arm)

    def own_compiler(self, arm):
        audit.need(audit.file_hash(self.tree(arm) / "rattle/build/rattle") == self.expected[arm], ("wrong compiler in", arm))

    def own_sources(self, arm):
        digest = hashlib.sha256(json.dumps(audit.manifest(self.tree(arm)), sort_keys=True).encode()).hexdigest()
        audit.need(digest == self.sources, ("changed sources in", arm))

    def stage(self, tag, arm, labels):
        folder, tree, base = self.out / tag, self.tree(arm), self.base(arm)
        folder.mkdir()
        self.own_compiler(arm)
        audit.need(not base.exists(), "output folder in the wrong state")
        command = ["/usr/bin/time", "-o", str((folder / "build.time").resolve()), "-f", "%e,%U,%S,%M,%x",
                   "bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}", "test", *COMMON, "--test_output=all", "--test_timeout=1800",
                   "--nocache_test_results", "--profile="+str((folder / "profile.gz").resolve())]
        audit.write(folder / "command.json", [*command, *labels])
        with (folder / "bazel.log").open("xb") as stream:
            code = audit.invoke([*command, *labels], tree, stream, self.deadline, (), folder / "sample.json")
        log = (folder / "bazel.log").read_text(errors="replace")
        if code:
            print("\n".join(log.splitlines()[-40:]), file=sys.stderr)
        used = audit.output(tree, base) / "rattle"
        audit.need(audit.file_hash(used) == self.expected[arm], "Bazel used another compiler")
        self.own_compiler(arm)
        self.own_sources(arm)
        # 0: every test passed. 3: all was built, and a test failed. Anything else says nothing about the test.
        audit.need(code in (0, 3), ("unexpected exit", code))
        lacking = sorted(set(re.findall(r"(\S+/src/\S+\.rt:\d+): this case lacks its error", log)))
        found = dict(passed=code == 0, lacking=lacking, lacks_the_case=any(at.endswith(case_at(tree)) for at in lacking),
                     verdict=sorted(set(re.findall(r"^"+re.escape(TEST)+r"\s+(.*)$", log, re.M))))
        audit.write(folder / "found.json", found)
        print(json.dumps(found, sort_keys=True), flush=True)
        audit.remove(base)

    def run(self):
        """A stage that fails doesn't stop the later ones. Each checks for itself what it needs."""
        state, stages = {}, dict(STAGES[self.work])
        while stages:
            tag = next(iter(stages))
            arm, labels = stages.pop(tag)
            print(time.strftime("%H:%M:%S"), tag, "with compiler", arm, *labels, flush=True)
            try:
                if time.monotonic() > self.deadline:
                    raise audit.Late("not started, since the time was over")
                self.stage(tag, arm, labels)
                state[tag] = "passed"
            except (audit.Late, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                state[tag] = f"{type(error).__name__}: {error}"
                print(tag, "failed.", state[tag], file=sys.stderr, flush=True)
            audit.write(self.out / "stages.json", state)
        return all(value == "passed" for value in state.values())


def report(out, stages):
    state = audit.read(out / "stages.json") if (out / "stages.json").exists() else {}
    problems = [f"{tag}: {state.get(tag, 'not started')}" for tag in stages if state.get(tag) != "passed"]
    found = {arm: audit.read(out / tag / "found.json") if (out / tag / "found.json").exists() else None for tag, (arm, _) in stages.items()}
    problems += [f"{TEST} doesn't pass with {arm}" for arm in "AB" if not (found[arm] and found[arm]["passed"])]
    if not any(found[name] and not found[name]["passed"] and found[name]["lacks_the_case"] for name in FAULTS):
        problems.append("no fault makes the test fail for its case, so it isn't shown to reach the branch")
    return dict(found=found, problems=problems)


def main():
    out = Path("times").resolve()
    words = sys.argv[1:]
    if words == ["check"]:
        check()
    elif len(words) == 3 and words[0] == "compilers" and words[2] in STAGES:
        compilers(Path(words[1]), words[2])
    elif len(words) == 2 and words[0] == "report" and words[1] in STAGES:
        result = report(out, STAGES[words[1]])
        result["inputs"] = (out / "inputs").read_text().splitlines()
        result["compilers"] = audit.read(out / "compilers.json")
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        sys.exit(1 if result["problems"] else 0)
    else:
        audit.need(len(words) == 3 and words[0] == "run" and words[2] in STAGES
                   and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled"
                   and os.environ.get("GITHUB_ACTIONS") == "true", "disposable runner of this repository only")
        audit.write(out / "flags.json", {"common": COMMON, "limit_s": LIMIT})
        sys.exit(0 if Pair(Path(words[1]).resolve(), out, words[2]).run() else 1)


if __name__ == "__main__":
    main()
