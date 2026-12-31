#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two compilers that differ in goals.patch prove the same sources, in four cold runs: A1 B1 B2 A2.

Each compiler has a copy of the unpatched parent of its own, in PAIR/A and PAIR/B, and a Bazel output folder of its own.
No file is ever moved between them. The compilers were built elsewhere, so the patches change nothing that is proved.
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

PATCHES = {"mixed-o3.patch": "526f396dd261b3da0d1b68da1777419ab4addb48ed4963a687686274c19d037e",
           "goals.patch": "3b9445ee11e19f4b7e522b26350e4e7c236e5ab9ae3d3687d6535bbae7c29c1c"}
GOALS = "rattle/compiler/proving/goals/src/"
CHANGED = {"mixed-o3.patch": [*(f".github/workflows/{name}.yml" for name in ("diff", "proofs", "speed")), "docs/BUILD_TIMES.md",
                              "rattle/bootstrap/steps.sh", "tools/ci/get-compiler", "tools/dev/test_ci.py"],
           "goals.patch": [GOALS+"plan.rt", *(GOALS+"plan/"+name+".rt" for name in ("hashed", "inherited", "offers", "opaque", "ranking"))]}
AT_O3 = "base heap proof_terms statements types"
LIMIT = 180*60  # seconds for all runs together. Without trouble they take about 110 minutes, and up to 150 on a slow runner.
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
WARM = [target+".tests" for target in audit.TARGETS]
# The measured runs come first, so that nothing after them can cost us their numbers.
STAGES = {
    "warmA": ("A", WARM), "warmB": ("B", WARM),
    "A1": ("A", audit.TARGETS), "B1": ("B", audit.TARGETS), "B2": ("B", audit.TARGETS), "A2": ("A", audit.TARGETS),
    "futuresA": ("A", audit.FUTURES), "futuresB": ("B", audit.FUTURES),
    "wideA": ("A", audit.WIDE), "wideB": ("B", audit.WIDE),
    "reject": ("B", [audit.SIMPLE]), "controls": ("B", audit.CONTROLS),
}


def git(*args):
    return subprocess.check_output(["git", *args])


def broken(data):
    """The proof with one wrong answer, which an earlier run had refused at WHERE."""
    lines = data.decode().split("\n")
    audit.need(lines.count(VALID) == 1 and INVALID not in lines, "ambiguous refusal")
    at = lines.index(VALID)
    audit.need(WHERE.endswith(f":{at+1}:{INVALID.rindex('known')+1}"), "the wrong answer isn't at the known place")
    lines[at] = INVALID
    return "\n".join(lines).encode()


def check():
    with tempfile.TemporaryDirectory() as folder:
        # On the parent's files, since the trial has replaced one that mixed-o3.patch changes too.
        parent = dict(os.environ, GIT_INDEX_FILE=str(Path(folder, "index")))
        subprocess.run(["git", "read-tree", "HEAD^"], env=parent, check=True)
        for name, pin in PATCHES.items():
            audit.need(audit.file_hash(HERE / name) == pin, ("not the reviewed patch", name))
            subprocess.run(["git", "apply", "--cached", "--whitespace=error-all", str(HERE / name)], env=parent, check=True)
            rows = [row.split("\t")[2] for row in git("apply", "--numstat", str(HERE / name)).decode().splitlines()]
            audit.need(rows == CHANGED[name], ("the patch changes other files", name, rows))
    # compiler.sh has to name the same crates and options as the patched get-compiler does.
    added = [line[1:].strip() for line in (HERE / "mixed-o3.patch").read_text().splitlines() if line.startswith("+")]
    audit.need(f"stage 3 build/last --only '{AT_O3}' \"${{o3[@]}}\"" in added
               and "o3=(-O3 --profile compiler/cli/rattle/profile.txt)" in added
               and f"--only '{AT_O3}' -O3 --profile compiler/cli/rattle/profile.txt\n" in (HERE / "compiler.sh").read_text(),
               "compiler.sh doesn't build what mixed-o3.patch builds")
    broken(git("show", "HEAD:"+TRIGGER))
    limits = audit.read(HERE / "limits.json")
    audit.need(set(limits["expected_generation_s"]) == {t.split(":")[1] for t in audit.TARGETS}, "limits for other theorems")


def above(crates, name):
    """The crates that use this one, directly or not, and itself."""
    below = {words[0]: set(words[1:]) for words in map(str.split, crates.splitlines())}
    audit.need(name in below, ("no such crate", name))
    found = {name}
    while more := {crate for crate, uses in below.items() if uses & found} - found:
        found |= more
    return found


def compilers(pair):
    """goals.patch is all that differs between the two compilers, and mixed-o3.patch is all that A adds."""
    out = Path("times")
    made = {"ordinary": Path("rattle/build"), **{name: pair / ("made-"+name) / "rattle/build" for name in ("A", "B", "again")}}
    ends = (".object", ".bodies", ".interface", ".rtc")
    parts = {name: {f.name: audit.file_hash(f) for f in (build / "stage3").iterdir() if f.name.endswith(ends) or f.name == "rattle"}
             for name, build in made.items()}
    sources = {name: audit.manifest(pair / name) for name in ("A", "B", "made-A", "made-B", "made-again")}
    generated = {name: audit.manifest(build / "compiler") for name, build in made.items()}
    crates = (made["A"] / "crates").read_text()
    differ = audit.different(parts["A"], parts["B"])
    data = dict(compilers={name: found["rattle"] for name, found in parts.items()},
                bytes={name: (build / "stage3/rattle").stat().st_size for name, build in made.items()},
                version=(made["A"] / "version").read_text().strip(), build_id=(made["A"] / "id").read_text().strip(),
                crates=len(crates.splitlines()), goals_changed=differ, mixed_changed=audit.different(parts["ordinary"], parts["A"]),
                sources=hashlib.sha256(json.dumps(sources["A"], sort_keys=True).encode()).hexdigest(), source_files=len(sources["A"]),
                usage={name: audit.usage(out / f"made-{name}.time") for name in ("A", "B", "again")})
    audit.write(out / "compilers.json", data)
    audit.need(sources["A"] == sources["B"], "the two copies to prove differ")
    audit.need(not audit.different(sources["made-A"], sources["made-again"]) and
               audit.different(sources["made-A"], sources["made-B"]) == CHANGED["goals.patch"], "the compilers' sources differ in other files")
    proved = {name: digest for name, digest in sources["made-A"].items() if name.split("/")[0] in ("rattle", "antt", "x86-model")}
    audit.need(audit.different(proved, sources["A"]) == ["rattle/bootstrap/steps.sh"], "A's sources differ in other files")
    audit.need(all(found == generated["ordinary"] for found in generated.values()), "different generated sources")
    audit.need(parts["again"] == parts["A"], "the same sources gave another compiler")
    audit.need(data["mixed_changed"] == sorted([name+".object" for name in AT_O3.split()] + ["rattle"]), "O3 changed other crates")
    audit.need("goals.object" in differ and "rattle" in differ and
               {name.rsplit(".", 1)[0] for name in differ if name != "rattle"} <= above(crates, "goals"),
               "goals.patch changed a crate that doesn't use it")
    audit.need(len({data["compilers"][name] for name in ("ordinary", "A", "B")}) == 3, "two of the compilers are the same")
    for name in ("version", "id"):
        texts = [(made[arm] / name).read_text() for arm in ("A", "B", "again")]
        audit.need(texts[0].strip() and len(texts[0].splitlines()) == 1 and len(set(texts)) == 1, ("different", name))
    for arm in "AB":
        audit.need(audit.file_hash(pair / arm / "rattle/build/rattle") == data["compilers"][arm], ("wrong compiler in", arm))
    print(json.dumps(data, indent=2, sort_keys=True))


def check_rejection(log):
    return bool(len(re.findall(r"(?m)^error:", log)) == 1 and re.search(r"(?m)^ +--> (?:[^\n]*/)?"+re.escape(WHERE)+r"$", log)
                and f"129 | {INVALID}\n" in log and "expected type " in log and "but this has type " in log
                and re.search(r"(?m)^found 1 error$", log) and not re.search(r"compiler bug|panicked at|another build of antt", log, re.I))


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
        source = tree / TRIGGER
        good = source.read_bytes()
        try:
            if reject:
                source.write_bytes(broken(good))
            with (folder / "bazel.log").open("xb") as stream:
                code = audit.invoke([*command, *labels], tree, stream, self.deadline, labels if measured else (), folder / "sample.json")
        finally:
            if reject:
                source.write_bytes(good)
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
            print(json.dumps(audit.metrics(folder, labels), sort_keys=True), flush=True)
            self.point(tag, labels)
        elif reject:
            audit.need(not (root / (audit.stem(audit.SIMPLE)+".theorem")).exists(), "invalid proof published")
            audit.fresh(audit.events(folder), "theorem", audit.SIMPLE)
            audit.need(check_rejection(log), "wrong rejection diagnostic")
        elif testing:
            audit.controls(results, labels)
        elif tag.startswith("futures"):
            for label in labels:
                audit.fresh(audit.events(folder), "theorem", label)
            keep(self.out / f"{tag}.json.gz", audit.every_file(root, [label[2:].split(":")[0] for label in labels]))
        else:
            audit.warm(audit.events(folder))
        if tag.startswith("wide"):
            keep(self.out / f"every{arm}.json.gz", audit.every_file(root))

    def point(self, tag, labels):
        """Both compilers' files are still there after B1 and wideB, so this can say where they differ."""
        other = {"B1": "A1", "wideB": "wideA"}.get(tag)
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
