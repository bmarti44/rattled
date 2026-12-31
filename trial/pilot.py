#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The parent and the parent with combined.patch prove two crates, in four cold runs: A1 B1 B2 A2.

A is the parent with its own compiler, in PAIR/A. B has the patch in its compiler and in the proofs that it checks, in PAIR/B.
Each has a Bazel output folder of its own. No file is ever moved between them.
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

PATCH, PIN = "combined.patch", "d44f51328aca03ceafef58d6d7eee96c1111416b06f4ada00886e16323673473"
# direct.patch answers 29 goals of `resolve` by hand, in the 15 files below Answers/. The rest is the new order and the goals that ask for it.
CHANGED = ["rattle/compiler/backend/codegen/optimizing/passes/simplify/proofs/Answers.antt",
           "rattle/compiler/proving/derivation/README.md", "rattle/compiler/proving/prover/src/generated/answers.rt",
           "rattle/compiler/resolve/proofs/Answers.antt", *(f"rattle/compiler/resolve/proofs/Answers/{name}.antt" for name in (
               "Body/Sizes", "Definitions/Members", "Headers/Sizes", "Headers/TypeDefinition", "Inferred/Marker", "Resolver/Loaded",
               "Scope/Bound/Nested", "Scope/Bound/Sharing/Order", "Scope/Generics", "Scope/Generics/Defaults",
               "Scope/NamedImpl/Arguments", "Scope/Returned", "Scope/Sizes", "Scope/Twins", "Steps/Derive")),
           "rattle/tests/prover/advice.sh"]
LIMIT = 180*60  # seconds for all runs together. Without trouble they should take about two hours.
# One goal of each crate that the patch names, made false by its loop's invariant. The search in the new order has to fail on it.
# Runs on a Mac refused both, each as the only goal of its function: the file, the change, the function, the goal, and the source that it is reported in.
FALSE = {
    audit.TARGETS[0]: ("proofs/Invariants/Scope/Path/Forms.antt", "λ form-index. Unit;", "λ form-index. ⊥;",
                       "scope-path-forms-impl-Scope-a-implies_form", "loop-form-init", "src/scope/path/forms.rt"),
    audit.TARGETS[1]: ("proofs/Invariants/Motion/Hoist.antt", "          (i-at ≤ now.analyses.now.graph.norder)\n", "          ⊥\n",
                       "motion-hoist-hoist", "loop-i-init", "src/motion/hoist.rt"),
}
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
WARM = [target+".tests" for target in audit.TARGETS]
# The measured runs come first, so that nothing after them can cost us their numbers.
STAGES = {
    "warmA": ("A", WARM), "warmB": ("B", WARM),
    "A1": ("A", audit.TARGETS), "B1": ("B", audit.TARGETS), "B2": ("B", audit.TARGETS), "A2": ("A", audit.TARGETS),
    "wideA": ("A", audit.WIDE), "wideB": ("B", audit.WIDE),
    "reject": ("B", audit.TARGETS), "controls": ("B", audit.CONTROLS),
}


def git(*args):
    return subprocess.check_output(["git", *args])


def place(label, name):
    return Path("rattle", label[2:].split(":")[0], name)


def broken(label, data):
    """The invariants of one loop, with a false one."""
    _, good, false, *_ = FALSE[label]
    text = data.decode()
    audit.need(text.count(good) == 1 and false not in text, ("ambiguous refusal", label))
    return text.replace(good, false).encode()


def check():
    audit.need(audit.file_hash(HERE / PATCH) == PIN, "not the reviewed patch")
    with tempfile.TemporaryDirectory() as folder:
        parent = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, "index")))
        subprocess.run(["git", "read-tree", "HEAD^"], env=parent, check=True)
        subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / PATCH)], env=parent, check=True)
    rows = [row.split("\t")[2] for row in git("apply", "--numstat", str(HERE / PATCH)).decode().splitlines()]
    audit.need(rows == CHANGED, ("the patch changes other files", rows))
    named, expected = audit.marks((HERE / PATCH).read_text()), audit.read(HERE / "expected.json")
    for label, (file, _, _, function, goal, _) in FALSE.items():
        crate = label.split(":")[1]
        audit.need(str(place(label, file)) not in CHANGED and f"{function}-{goal}" in named[crate], ("the false goal has no name", label))
        audit.need(len(named[crate]) == len(set(named[crate])) == expected[crate]["names"], ("another number of names", crate))
        broken(label, git("show", f"HEAD:{place(label, file)}"))
    crates = {label.split(":")[1] for label in audit.TARGETS}
    limits = audit.read(HERE / "limits.json")
    audit.need(set(limits["expected_check_s"]) == set(limits["most_without_explanation_s"]) == set(expected) == crates,
               "limits for other theorems")


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def compilers(pair):
    """A is the parent's ordinary compiler. B differs from it only where the patch does, in what is built and in what is proved."""
    out = Path("times")
    made = {"ordinary": Path("rattle/build"), **{name: pair / ("made-"+name) / "rattle/build" for name in ("A", "B")}}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in made.items()}
    sources = {name: audit.manifest(pair / name) for name in ("A", "B", "made-A", "made-B")}
    generated = {name: audit.manifest(build / "compiler") for name, build in made.items()}
    crates = (made["A"] / "crates").read_text()
    differ = audit.different(parts["A"], parts["B"])
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()},
                bytes={name: (build / "stage3/rattle").stat().st_size for name, build in made.items()},
                version=(made["A"] / "version").read_text().strip(), build_id=(made["A"] / "id").read_text().strip(),
                crates=len(crates.splitlines()), changed=differ,
                sources={arm: hashlib.sha256(json.dumps(sources[arm], sort_keys=True).encode()).hexdigest() for arm in "AB"},
                source_files=len(sources["A"]), usage={name: audit.usage(out / f"made-{name}.time") for name in ("A", "B")})
    audit.write(out / "compilers.json", data)
    audit.need(audit.different(sources["A"], sources["B"]) == audit.different(sources["made-A"], sources["made-B"]) == sorted(CHANGED),
               "the two arms' sources differ in other files")
    for arm in "AB":
        proved = {name: digest for name, digest in sources["made-"+arm].items() if name.split("/")[0] in ("rattle", "antt", "x86-model")}
        audit.need(proved == sources[arm], ("the compiler has other sources than what it proves", arm))
    audit.need(all(found == generated["ordinary"] for found in generated.values()), "different generated sources")
    audit.need(parts["A"] == parts["ordinary"], "compiler.sh doesn't make the ordinary compiler from the same sources")
    audit.need("prover.object" in differ and "rattle" in differ and
               {name.rsplit(".", 1)[0] for name in differ if name != "rattle"} <= above(crates, "prover"),
               "the patch changed a crate that doesn't use `prover`")
    for name in ("version", "id"):
        texts = [(made[arm] / name).read_text() for arm in ("A", "B")]
        audit.need(texts[0].strip() and len(texts[0].splitlines()) == 1 and len(set(texts)) == 1, ("different", name))
    for arm in "AB":
        audit.need(audit.file_hash(pair / arm / "rattle/build/rattle") == data["compilers"][arm], ("wrong compiler in", arm))
    print(json.dumps(data, indent=2, sort_keys=True))


def check_rejection(log, label):
    """Bazel's report of this theorem has one error, about the false goal and no other."""
    title = f": Checking the theorem of {label} failed: (Exit 1)"
    found = [part for part in re.split(r"(?m)^(?=ERROR: |INFO: |WARNING: |Target )", log) if title in part.split("\n")[0]]
    _, _, _, function, goal, source = FALSE[label]
    return bool(len(found) == 1 and re.findall(r"(?m)^error: (.*)$", found[0]) == [f"`{function}` has goals that its tactic doesn't prove"]
                and re.search(r"(?m)^ +--> (?:[^\n]*/)?" + re.escape(source) + r":\d+:\d+$", found[0])
                and re.findall(r"(?m)^    goal (\S+), line \d+ :", found[0]) == [goal] and re.search(r"(?m)^found 1 error$", found[0])
                and not re.search(r"compiler bug|panicked at|another build of antt", log, re.I))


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
        measured, testing, reject = tag in audit.ORDER or tag.startswith("wide"), tag == "controls", tag == "reject"
        if measured or reject:
            # wideA and wideB have nothing to move away, unless an earlier stage made it.
            audit.evict(audit.output(tree, base), self.pair / ("retired-"+tag), labels, folder / "evicted.json")
        else:
            audit.need(base.exists() != tag.startswith("warm"), "output folder in the wrong state")
        common = [*COMMON, *(["--//bazel:antt=//:build/antt"] if (tree / "rattle/build/antt").exists() else [])]
        command = ["/usr/bin/time", "-o", str((folder / "build.time").resolve()), "-f", "%e,%U,%S,%M,%x",
                   "bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}",
                   "test" if testing else "build", *common, "--profile="+str((folder / "profile.gz").resolve())]
        told = self.pair / (tag+".events")
        if testing:
            command.extend([*TEST_FLAGS, "--build_event_json_file="+str(told)])
        else:
            command.append("--output_groups=" + ("crate_theorem" if reject else "own_proofs"))
        audit.write(folder / "command.json", [*command, *labels])
        good = {tree / place(label, FALSE[label][0]): label for label in labels} if reject else {}
        good = {source: (label, source.read_bytes()) for source, label in good.items()}
        try:
            for source, (label, data) in good.items():
                source.write_bytes(broken(label, data))
            with (folder / "bazel.log").open("xb") as stream:
                code = audit.invoke([*command, *labels], tree, stream, self.deadline, labels if measured else (), folder / "sample.json")
        finally:
            for source, (_, data) in good.items():
                source.write_bytes(data)
        log = (folder / "bazel.log").read_text(errors="replace")
        if code != int(reject):
            print("\n".join(log.splitlines()[-25:]), file=sys.stderr)
        if testing:
            with told.open() as opened:
                results = [event for event in map(json.loads, opened) if "testSummary" in event or "testResult" in event]
            audit.write(folder / "tests.json", results)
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
            self.point(tag, labels)
            print(json.dumps(audit.metrics(folder, labels), sort_keys=True), flush=True)
        elif reject:
            for label in labels:
                audit.need(not (root / (audit.stem(label)+".theorem")).exists(), ("invalid proof published", label))
                audit.fresh(audit.events(folder), "theorem", label)
                audit.need(check_rejection(log, label), ("wrong rejection diagnostic", label))
        elif testing:
            audit.controls(results, labels)
        else:
            audit.warm(audit.events(folder))
        if tag.startswith("wide"):
            keep(self.out / f"every{arm}.json.gz", audit.every_file(root))

    def point(self, tag, labels):
        """Both compilers' files are still there after B1 and wideB, so this can say where they differ.

        B2 and A2 remove them. So the modules that differ are kept first, and then compared."""
        other = {"B1": "A1", "wideB": "wideA"}.get(tag)
        if not other or not (self.out / other / "outputs.json").exists():
            return
        names = audit.different(*(audit.read(self.out / name / "outputs.json") for name in (other, tag)))
        a, b = (audit.output(self.tree(arm), self.base(arm)) for arm in "AB")
        audit.write(self.out / tag / "differences.json", {name: audit.first_difference(a / name, b / name) for name in names})
        caches = {label.split(":")[1]: [root / (audit.stem(label)+".theorem.cache") for root in (a, b)] for label in labels if tag == "B1"}
        left_out = {crate: audit.pack(self.out / tag / (crate+".modules.tar.gz"), *folders) for crate, folders in caches.items()}
        if any(left_out.values()):
            audit.write(self.out / tag / "modules-not-kept.json", left_out)
        for crate, folders in caches.items():
            audit.write(self.out / tag / (crate+".modules.json"), audit.compare_caches(*folders))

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
            except (audit.Late, OSError, ValueError, LookupError) as error:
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
        for name in ("inputs", "image", "ordinary.time"):
            result[name] = (out / name).read_text().splitlines()
        result["compilers"] = audit.read(out / "compilers.json")
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        sys.exit(1 if result["problems"] else 0)
    else:
        audit.need(len(words) == 2 and words[0] == "run" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled"
                   and os.environ.get("GITHUB_ACTIONS") == "true", "disposable runner of this repository only")
        audit.write(out / "flags.json", {"common": COMMON, "test": TEST_FLAGS, "limit_s": LIMIT})
        sys.exit(0 if Pair(Path(words[1]).resolve(), out).run() else 1)


if __name__ == "__main__":
    main()
