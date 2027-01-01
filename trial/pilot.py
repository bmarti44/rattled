#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two compilers prove the theorem of simplify in cold runs, one theorem per command. limits.json has the question.

A is the base with its own compiler, and C the base with hints.patch. R is C with only the lines that say "by rules".
Each has a copy of its sources to prove, in PAIR/A and so on, and a Bazel output folder of its own. No file is ever moved
between them.
"""
import gzip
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

PATCHES = {"C": "hints.patch"}
# An invariant that is made false. hints.patch has a line for the goal that then fails, and it has to fail in each arm.
FALSE = ("rattle/compiler/backend/codegen/optimizing/passes/simplify/proofs/Invariants/Motion/Hoist.antt",
         "          (i-at ≤ now.analyses.now.graph.norder)\n", "          ⊥\n", "motion-hoist-hoist", "loop-i-init", "src/motion/hoist.rt")
HINTS = "/".join(FALSE[0].split("/")[:-3] + ["Hints.antt"])
LIMIT = 120*60  # seconds for all runs together. Without trouble they take about an hour.
COMMON = [
    "--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432",
]
WARM = [target+".tests" for target in audit.TARGETS.values()]
# The measured runs come first, so that nothing after them can cost us their numbers.
STAGES = {
    **{"warm"+arm: (arm, WARM) for arm in "AC"},
    **{f"{name}-{run}": ("C" if run[0] == "R" else run[0], (audit.TARGETS[name],)) for name, runs in audit.RUNS.items() for run in runs},
    **{"reject"+arm: (arm, (audit.TARGETS["simplify"],)) for arm in "AC"},
}


def git(*args):
    return subprocess.check_output(["git", *args])


def files(patch):
    return [row.split("\t")[2] for row in git("apply", "--numstat", str(HERE / patch)).decode().splitlines()]


def check():
    with tempfile.TemporaryDirectory() as folder:
        for name, patch in PATCHES.items():
            index = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, name)))
            subprocess.run(["git", "read-tree", "HEAD^"], env=index, check=True)
            subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / patch)], env=index, check=True)
            hints = [file for file in files(patch) if not file.startswith("rattle/compiler/proving/")]
            audit.need(hints == [HINTS], ("other files", name, hints))
    text = git("show", "HEAD^:"+FALSE[0]).decode()
    audit.need(text.count(FALSE[1]) == 1 and FALSE[2] not in text, "ambiguous refusal")
    audit.need(f"\n+-- {FALSE[3]}-{FALSE[4]}" in (HERE / PATCHES["C"]).read_text(), "no hint for the false goal")


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def compilers(pair):
    """A patch is all that differs between A and another arm, in what is built and in what is proved."""
    out = Path("times")
    made = {name: pair / ("made-"+name) / "rattle/build" for name in "AC"}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in made.items()}
    sources = {name: audit.manifest(pair / name) for name in [*made, *("made-"+name for name in made)]}
    generated = {name: audit.manifest(build / "compiler") for name, build in made.items()}
    crates = (made["A"] / "crates").read_text()
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()},
                version=(made["A"] / "version").read_text().strip(), build_id=(made["A"] / "id").read_text().strip(),
                changed={name: audit.different(parts["A"], parts[name]) for name in PATCHES},
                sources={name: hashlib.sha256(json.dumps(sources[name], sort_keys=True).encode()).hexdigest() for name in made},
                usage={name: audit.usage(out / f"made-{name}.time") for name in made})
    audit.write(out / "compilers.json", data)
    for name, patch in PATCHES.items():
        audit.need(audit.different(sources["A"], sources[name]) == audit.different(sources["made-A"], sources["made-"+name])
                   == sorted(files(patch)), ("other sources differ", name))
        audit.need({file.rsplit(".", 1)[0] for file in data["changed"][name] if file != "rattle"}
                   <= above(crates, "proof_terms") | above(crates, "prover"), ("the change reaches a crate that doesn't use it", name))
    for name in made:
        proved = {file: it for file, it in sources["made-"+name].items() if file.split("/")[0] in ("rattle", "antt", "x86-model")}
        audit.need(proved == sources[name], ("the compiler has other sources than what it proves", name))
        audit.need(generated[name] == generated["A"], "different generated sources")
        audit.need(audit.file_hash(pair / name / "rattle/build/rattle") == data["compilers"][name], ("wrong compiler in", name))
        for it in ("version", "id"):
            audit.need((made[name] / it).read_text() == (made["A"] / it).read_text() != "", ("different", it))
    audit.need(len(set(data["compilers"].values())) == len(made), "two of the compilers are the same")
    print(json.dumps(data, indent=2, sort_keys=True))


def refused(log):
    """What Bazel's report of the theorem says: one error, about the false goal and no other, with the words about it."""
    title = f": Checking the theorem of {audit.TARGETS['simplify']} failed: (Exit 1)"
    found = [part for part in re.split(r"(?m)^(?=ERROR: |INFO: |WARNING: |Target )", log) if title in part.split("\n")[0]]
    _, _, _, function, goal, source = FALSE
    audit.need(len(found) == 1 and re.findall(r"(?m)^error: (.*)$", found[0]) == [f"`{function}` has goals that its tactic doesn't prove"]
               and re.search(r"(?m)^ +--> (?:[^\n]*/)?" + re.escape(source) + r":\d+:\d+$", found[0])
               and re.findall(r"(?m)^    goal (\S+), line \d+ :", found[0]) == [goal] and re.search(r"(?m)^found 1 error$", found[0])
               and not re.search(r"compiler bug|panicked at|another build of antt", log, re.I), "wrong words for the refusal")
    return found[0][found[0].index("error: "):]


def by_rules(text):
    """Without the lines of the goals that the facts alone prove."""
    kept = [line for line in text.splitlines(keepends=True) if not line.startswith("-- ") or ": " not in line or " by rules: " in line]
    audit.need(0 < sum(" by rules: " in line for line in kept) < text.count(": "), "no such lines")
    return "".join(kept)


def keep(file, data):
    file.write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))


class Pair:
    def __init__(self, pair, out):
        self.pair, self.out = pair, out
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
        audit.need(digest == self.sources[arm], ("changed sources in", arm))

    def stage(self, tag, arm, labels):
        folder, tree, base = self.out / tag, self.tree(arm), self.base(arm)
        folder.mkdir()
        self.own_compiler(arm)
        measured, reject = "-" in tag, tag.startswith("reject")
        if measured or reject:
            audit.evict(audit.output(tree, base), self.pair / ("retired-"+tag), labels, folder / "evicted.json")
        else:
            audit.need(base.exists() != tag.startswith("warm"), "output folder in the wrong state")
        command = ["/usr/bin/time", "-o", str((folder / "build.time").resolve()), "-f", "%e,%U,%S,%M,%x",
                   "bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}", "build", *COMMON,
                   "--profile="+str((folder / "profile.gz").resolve()), "--output_groups=" + ("crate_theorem" if reject else "own_proofs")]
        audit.write(folder / "command.json", [*command, *labels])
        source = tree / (HINTS if tag.endswith("-R1") else FALSE[0])
        good = source.read_bytes()
        try:
            if reject:
                source.write_bytes(good.decode().replace(FALSE[1], FALSE[2]).encode())
            elif tag.endswith("-R1"):
                source.write_text(by_rules(good.decode()))
            with (folder / "bazel.log").open("xb") as stream:
                code = audit.invoke([*command, *labels], tree, stream, self.deadline, labels if measured else (), folder / "sample.json")
        finally:
            source.write_bytes(good)
        log = (folder / "bazel.log").read_text(errors="replace")
        if code != int(reject):
            print("\n".join(log.splitlines()[-60:]), file=sys.stderr)
        root = audit.output(tree, base)
        used = root / "rattle"
        audit.write(folder / "compiler.json", dict(arm=arm, sha256=audit.file_hash(used), file=[used.stat().st_dev, used.stat().st_ino]))
        audit.need(audit.file_hash(used) == self.expected[arm], "Bazel used another compiler")
        self.own_compiler(arm)
        self.own_sources(arm)
        audit.need(code == int(reject), ("unexpected exit", code))
        audit.usage(folder / "build.time", code)
        if measured:
            audit.write(folder / "outputs.json", audit.outputs(root, labels))
            print(json.dumps(audit.metrics(folder, labels), sort_keys=True), flush=True)
            if tag.endswith("-C1"):
                caches = [audit.output(self.tree(it), self.base(it)) / (audit.stem(labels[0])+".theorem.cache") for it in ("A", arm)]
                audit.write(folder / "modules.json", audit.compare_caches(*caches))
        elif reject:
            audit.need(not (root / (audit.stem(labels[0])+".theorem")).exists(), "a false theorem was published")
            (folder / "refused.txt").write_text(refused(log))
        else:
            audit.warm(audit.events(folder))

    def run(self):
        """A stage that fails doesn't stop the later ones. Each checks for itself what it needs."""
        state = {}
        for tag, (arm, labels) in STAGES.items():
            print(time.strftime("%H:%M:%S"), tag, "with compiler", arm, *labels, flush=True)
            try:
                if time.monotonic() > self.deadline:
                    raise audit.Late("not started, since the time was over")
                self.stage(tag, arm, labels)
                state[tag] = "passed"
            except (audit.Late, OSError, ValueError, KeyError) as error:
                state[tag] = f"{type(error).__name__}: {error}"
                print(tag, "failed.", state[tag], file=sys.stderr, flush=True)
            audit.write(self.out / "stages.json", state)
        return all(value == "passed" for value in state.values())


def report(out):
    """What there is. Nothing here is a claim: limits.json says what follows from it."""
    state = audit.read(out / "stages.json") if (out / "stages.json").exists() else {}
    problems = [f"{tag}: {state.get(tag, 'not started')}" for tag in STAGES if state.get(tag) != "passed"]
    rows, modules = {}, {}
    for crate, tags in audit.RUNS.items():
        for run in tags:
            tag = f"{crate}-{run}"
            try:
                row = audit.metrics(out / tag, (audit.TARGETS[crate],))["targets"][audit.TARGETS[crate]]
            except (OSError, ValueError, KeyError) as error:
                problems.append(f"{tag} can't be read: {error}")
                continue
            found = row["families"]
            rows[tag] = dict({key: row[key] for key in ("command_s", "generation_s", "check_s", "cpu_lower_s", "generation_cpu_s", "peak_mib", "declarations")},
                             answers=found.get("answers"), families_s={name: round(it["elab_s"]+it["kernel_s"], 2) for name, it in found.items()},
                             all_s=round(sum(it["elab_s"]+it["kernel_s"] for it in found.values()), 1), all_steps=sum(it["steps"] for it in found.values()),
                             all_kernel_steps=sum(it["kernel_steps"] for it in found.values()))
            if run.endswith("2"):
                both = [out / name / "outputs.json" for name in (tag, tag[:-1]+"1")]
                if all(file.exists() for file in both) and audit.read(both[0]) != audit.read(both[1]):
                    problems.append(f"two runs of {tag[:-1]} wrote different files")
            if not (out / tag / "modules.json").exists():
                continue
            different, kinds = audit.read(out / tag / "modules.json"), {}
            for it in different["different"].values():
                for name, its in it["changed"].items():
                    kinds.setdefault(" ".join(its), []).append(name)
            modules[tag] = dict(modules=different["modules"], different=len(different["different"]), only_in_one=different["only_in_one"][:20],
                                added=sum((it["added"] for it in different["different"].values()), [])[:20],
                                gone=sum((it["gone"] for it in different["different"].values()), [])[:20],
                                changed={key: [len(names), names[:12]] for key, names in kinds.items()},
                                heads=sorted({key for it in different["different"].values() for key in it["head"]}))
    words = {arm: (out / f"reject{arm}/refused.txt").read_text() for arm in "AC" if (out / f"reject{arm}/refused.txt").exists()}
    return dict(rows=rows, modules=modules, problems=problems, refused=words, same_refusal=len(words) == 2 and len(set(words.values())) == 1,
                limits=audit.read(HERE / "limits.json"))


def main():
    out = Path("times").resolve()
    words = sys.argv[1:]
    if words == ["check"]:
        check()
    elif len(words) == 2 and words[0] == "compilers":
        compilers(Path(words[1]))
    elif words == ["report"]:
        result = report(out)
        result["inputs"] = (out / "inputs").read_text().splitlines()
        result["compilers"] = audit.read(out / "compilers.json")
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        sys.exit(1 if result["problems"] else 0)
    else:
        audit.need(len(words) == 2 and words[0] == "run" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled"
                   and os.environ.get("GITHUB_ACTIONS") == "true", "disposable runner of this repository only")
        audit.write(out / "flags.json", {"common": COMMON, "limit_s": LIMIT})
        sys.exit(0 if Pair(Path(words[1]).resolve(), out).run() else 1)


if __name__ == "__main__":
    main()
