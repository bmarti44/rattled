#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two compilers that differ in one commit prove the same sources, in four cold runs: A1 B1 B2 A2.

A is the base's compiler and B has the commit that states the goals of functions side by side. Both also have stages.patch,
which only says when each stage of a theorem step begins. Each has a copy of the base of its own to prove, in PAIR/A and
PAIR/B, and a Bazel output folder of its own. No file is ever moved between them. So the change is in no source that is
proved here. Three more compilers have a planted fault each and run only on two small crates, without Bazel.
"""
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit  # noqa: E402
import direct  # noqa: E402

# A test that gets the checked logic. Only its script is read, for where that lies. With a list of output groups, even the default one, Bazel doesn't lay out the files that the test finds.
DIRECT = "//tests/prover:large_test"
OWN_PROOFS = ["--output_groups=own_proofs"]

PROVER = "rattle/compiler/proving/prover/"
STATING, THEOREM = PROVER+"src/theorem/stating.rt", PROVER+"src/theorem.rt"
CHANGED = [PROVER+"proofs/Answers/Theorem/Stating.antt", PROVER+"proofs/Invariants/Theorem/Stating.antt", THEOREM, STATING,
           "rattle/tests/prover/BUILD.bazel", "rattle/tests/prover/threads.sh"]
STAGES_PATCH = ("stages.patch", [PROVER+"src/generated.rt", PROVER+"src/lib.rt", THEOREM, PROVER+"src/timeline.rt"])
# The commit and the patches of each compiler. In X and Y a function whose name begins with `fails_` has an error while its
# goals are stated. X is A with that and Y is B with that, where one with `_late` at its end also takes half a second. F is Y
# with the functions' results in the wrong order.
TWO_OLD, TWO_NEW = ("fault-two-old.patch", [STATING]), ("fault-two-new.patch", [STATING])
COMPILERS = {
    "A": ("HEAD^^", [STAGES_PATCH]), "B": ("HEAD^", [STAGES_PATCH]), "X": ("HEAD^^", [STAGES_PATCH, TWO_OLD]),
    "Y": ("HEAD^", [STAGES_PATCH, TWO_NEW]), "F": ("HEAD^", [STAGES_PATCH, TWO_NEW, ("fault-order.patch", [THEOREM])]),
}
LIMIT = 190*60  # seconds for all runs together. Without trouble they take about 125 minutes, and up to 160 on a slow runner.
COMMON = [
    "--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432",
]
WARM = [target+".tests" for target in audit.TARGETS]
# `logic` only makes in A what `direct` makes in B, since all files are compared at the end.
# `direct` takes a minute and has answers that nothing else gives, so it doesn't wait for the end. The measured runs come before
# all that is only compared once, so that nothing after them can cost us their numbers.
STAGES = {
    "warmA": ("A", WARM), "warmB": ("B", WARM), "logic": ("A", [DIRECT]), "direct": ("B", [DIRECT]),
    "A1": ("A", audit.TARGETS), "B1": ("B", audit.TARGETS), "B2": ("B", audit.TARGETS), "A2": ("A", audit.TARGETS),
    "smallA": ("A", audit.SMALL), "smallB": ("B", audit.SMALL), "planted": ("B", audit.SMALL[-2:])
}


def git(*args):
    return subprocess.check_output(["git", *args])


def check():
    changed = git("diff", "--name-only", "--no-renames", "HEAD^^", "HEAD^").decode().split()
    audit.need(changed == CHANGED, ("the change is in other files", changed))
    with tempfile.TemporaryDirectory() as folder:
        for name, (commit, patches) in COMPILERS.items():
            index = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, name)))
            subprocess.run(["git", "read-tree", commit], env=index, check=True)
            for patch, files in patches:
                subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / patch)], env=index, check=True)
                rows = [row.split("\t")[2] for row in git("apply", "--numstat", str(HERE / patch)).decode().splitlines()]
                audit.need(rows == files, ("the patch is in other files", patch, rows))
    limits = audit.read(HERE / "limits.json")
    audit.need(set(limits["expected_goals_share"]) == {t.split(":")[1] for t in audit.TARGETS}, "limits for other theorems")


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def compilers(pair):
    """Only the commit differs between A and B, and only a patch between each of the others and the one it is made from."""
    out = Path("times")
    made = {name: pair / ("made-"+name) / "rattle/build" for name in COMPILERS}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in made.items()}
    copies = {arm: audit.manifest(pair / arm) for arm in "AB"}
    sources = {name: audit.manifest(pair / ("made-"+name)) for name in made}
    generated = {name: audit.manifest(build / "compiler") for name, build in made.items()}
    crates = (made["A"] / "crates").read_text()
    differ = audit.different(parts["A"], parts["B"])
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()},
                bytes={name: (build / "stage3/rattle").stat().st_size for name, build in made.items()},
                version=(made["A"] / "version").read_text().strip(), build_id=(made["A"] / "id").read_text().strip(),
                crates=len(crates.splitlines()), changed=differ,
                sources=hashlib.sha256(json.dumps(copies["A"], sort_keys=True).encode()).hexdigest(), source_files=len(copies["A"]),
                usage={name: audit.usage(out / f"made-{name}.time") for name in made})
    audit.write(out / "compilers.json", data)
    audit.need(copies["A"] == copies["B"], "the copies to prove differ")
    for one, other, files in (("A", "B", CHANGED), ("A", "X", [STATING]), ("B", "Y", [STATING]), ("Y", "F", [THEOREM])):
        found = audit.different(sources[one], sources[other])
        audit.need(found == files, ("the compilers' sources differ in other files", one, other, found))
    proved = {name: digest for name, digest in sources["A"].items()
              if name.split("/")[0] in ("rattle", "antt", "x86-model")}
    found = audit.different(proved, copies["A"])
    audit.need(found == STAGES_PATCH[1], ("A was built from other sources than those to prove", found))
    audit.need(all(found == generated["A"] for found in generated.values()), "different generated sources")
    audit.need("prover.object" in differ and "rattle" in differ and
               {name.rsplit(".", 1)[0] for name in differ if name != "rattle"} <= above(crates, "prover"),
               "the change reaches a crate that doesn't use it")
    audit.need(len(set(data["compilers"].values())) == len(made), "two of the compilers are the same")
    for name in ("version", "id"):
        texts = [(build / name).read_text() for build in made.values()]
        audit.need(texts[0].strip() and len(texts[0].splitlines()) == 1 and len(set(texts)) == 1, ("different", name))
    for arm in "AB":
        audit.need(audit.file_hash(pair / arm / "rattle/build/rattle") == data["compilers"][arm], ("wrong compiler in", arm))
    print(json.dumps(data, indent=2, sort_keys=True))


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
        audit.need(digest == self.sources, ("changed sources in", arm))

    def stage(self, tag, arm, labels):
        folder, tree, base = self.out / tag, self.tree(arm), self.base(arm)
        folder.mkdir()
        self.own_compiler(arm)
        if tag == "planted":
            root = audit.output(tree, base)
            audit.write(folder / "noticed.json", {label: audit.planted(root, label, self.pair / "planted") for label in labels})
            return
        measured, warming = tag in audit.ORDER, tag.startswith("warm")
        if measured:
            audit.evict(audit.output(tree, base), self.pair / ("retired-"+tag), labels, folder / "evicted.json")
        else:
            audit.need(base.exists() != warming, "output folder in the wrong state")
        command = ["/usr/bin/time", "-o", str((folder / "build.time").resolve()), "-f", "%e,%U,%S,%M,%x",
                   "bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}", "build", *COMMON,
                   "--profile="+str((folder / "profile.gz").resolve()), *(OWN_PROOFS if labels != [DIRECT] else [])]
        audit.write(folder / "command.json", [*command, *labels])
        with (folder / "bazel.log").open("xb") as stream:
            code = audit.invoke([*command, *labels], tree, stream, self.deadline, labels if measured else (), folder / "sample.json")
        log = (folder / "bazel.log").read_text(errors="replace")
        if code:
            print("\n".join(log.splitlines()[-25:]), file=sys.stderr)
        root = audit.output(tree, base)
        used = root / "rattle"
        audit.write(folder / "compiler.json", dict(arm=arm, sha256=audit.file_hash(used), file=[used.stat().st_dev, used.stat().st_ino]))
        audit.need(audit.file_hash(used) == self.expected[arm], "Bazel used another compiler")
        self.own_compiler(arm)
        self.own_sources(arm)
        groups = sorted({label[2:].split(":")[0] for label in labels})
        audit.need(code == 0, ("unexpected exit", code))
        audit.usage(folder / "build.time", code)
        if measured:
            audit.write(folder / "outputs.json", audit.outputs(root, labels))
            print(json.dumps(audit.metrics(folder, labels), sort_keys=True), flush=True)
            self.point(tag, labels)
        elif tag.startswith("small"):
            for label in labels:
                audit.fresh(audit.events(folder), "theorem", label)
            keep(self.out / f"{tag}.json.gz", audit.every_file(root, groups))
            keep(self.out / f"every{arm}.json.gz", audit.every_file(root))
        elif tag == "direct":
            script = root / (audit.stem(DIRECT) + ".sh")
            found = direct.run(script, {name: self.pair / f"made-{name}/rattle/build/stage3/rattle" for name in COMPILERS}, self.expected,
                               self.pair / "direct")
            audit.write(folder / "found.json", found)
            print(json.dumps(found, sort_keys=True), flush=True)
            audit.need(all(found["holds"].values()), ("these don't hold", [name for name, it in found["holds"].items() if not it]))
        elif warming:
            audit.warm(audit.events(folder))

    def point(self, tag, labels):
        """Both compilers' files are still there after B1, so this can say where they differ."""
        other = {"B1": "A1"}.get(tag)
        if not other or not (self.out / other / "outputs.json").exists():
            return
        names = audit.different(*(audit.read(self.out / name / "outputs.json") for name in (other, tag)))
        a, b = (audit.output(self.tree(arm), self.base(arm)) for arm in "AB")
        audit.write(self.out / tag / "differences.json", {name: audit.first_difference(a / name, b / name) for name in names})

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


def main():
    out = Path("times").resolve()
    words = sys.argv[1:]
    if words == ["check"]:
        check()
    elif len(words) == 2 and words[0] == "compilers":
        compilers(Path(words[1]))
    elif words == ["report"]:
        result = audit.report(out, STAGES)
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
