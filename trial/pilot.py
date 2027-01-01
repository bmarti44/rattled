#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two compilers that differ in the change prove the same sources. The trial is two jobs on two machines, so that neither
can disturb the other.

order: `proof_terms` alone in four cold runs, B1 A1 A2 B2. Before each, the swap and the page cache are emptied. If its check
takes longer with the change in both pairs, four more runs follow in the same order, on the same machine without any swap.
branches: whether both compilers write the same files for crates that reach each branch of the change, for the library, for
a program's verdict, and for `simplify` and `resolve`. Eight more compilers have a planted fault each, two for each of four
branches. Of each two at least one has to change a file of the crates that reach that branch.

A is the base's compiler and B has the commit of uses-direct. Each has a copy of the base of its own to prove, in PAIR/A and
PAIR/B, and a Bazel output folder of its own. No file is ever moved between them. So the change is in no source that is
proved here.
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

GOALS = "rattle/compiler/proving/goals/src/"
CHANGED = [GOALS+"plan.rt", *(GOALS+"plan/"+name+".rt" for name in ("hashed", "inherited", "offers", "opaque", "ranking"))]
# Each fault is only in the list without terms. The first of a branch loses what the branch adds, and the second gets it wrong.
FAULTS = {
    "lock-lost": "offers", "lock-forgotten": "offers", "cycle-lost": "ranking", "cycle-partial": "offers",
    "inherited-lost": "inherited", "inherited-uncalled": "inherited", "pointer-lost": "offers", "pointer-reach": "offers",
}
# The base's compiler as an earlier run built it. A has to be the same, byte for byte.
ORDINARY = (HERE / "ordinary").read_text().strip()
LIMIT = 190*60  # seconds for all runs of a job together
COMMON = [
    "--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432",
]
WARM = [target+".tests" for target in audit.TARGETS]
STAGES = {
    "order": {"warmA": ("A", WARM), "warmB": ("B", WARM),
              "B1": ("B", audit.TARGETS), "A1": ("A", audit.TARGETS), "A2": ("A", audit.TARGETS), "B2": ("B", audit.TARGETS)},
    "branches": {"smallA": ("A", audit.SMALL), "smallB": ("B", audit.SMALL), "planted": ("B", audit.SMALL[-2:]),
                 **{name: (name, audit.WITNESS[name.split("-")[0]]) for name in FAULTS},
                 "wideA": ("A", audit.WIDE), "wideB": ("B", audit.WIDE)},
}
# Only if the first four show a longer check with the change in both pairs.
AGAIN = {"B3": ("B", audit.TARGETS), "A3": ("A", audit.TARGETS), "A4": ("A", audit.TARGETS), "B4": ("B", audit.TARGETS)}
ARMS = {"order": ["A", "B"], "branches": ["A", "B", *FAULTS]}
SWAP = "/mnt/more-swap"  # tools/ci/make-room made it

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


def keep(file, data):
    file.write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))


def level(with_swap, file):
    """Every measured run starts alike: nothing in swap, no page cache, and free memory in one piece again."""
    def root(*command):
        subprocess.run(["sudo", "-n", *command], check=True, stdout=subprocess.DEVNULL)
    before = audit.machine()
    root("swapoff", "-a")
    if with_swap:
        root("swapon", SWAP)
    os.sync()
    root("sh", "-c", "echo 3 > /proc/sys/vm/drop_caches; echo 1 > /proc/sys/vm/compact_memory")
    time.sleep(5)
    after = audit.machine()
    audit.write(file, dict(before=before, after=after))
    audit.need(after["SwapFree"] == after["SwapTotal"] and (after["SwapTotal"] > 0) == with_swap, "the swap isn't as it should be")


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
        if tag == "planted":
            root = audit.output(tree, base)
            audit.write(folder / "noticed.json", {label: audit.planted(root, label, self.pair / "planted") for label in labels})
            return
        measured, faulty = tag in audit.ORDER or tag in AGAIN, arm in FAULTS
        if measured:
            audit.evict(audit.output(tree, base), self.pair / ("retired-"+tag), labels, folder / "evicted.json")
            level(tag in audit.ORDER, folder / "level.json")
        else:
            audit.need(base.exists() == tag.startswith("wide"), "output folder in the wrong state")
        command = ["/usr/bin/time", "-o", str((folder / "build.time").resolve()), "-f", "%e,%U,%S,%M,%x",
                   "bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}", "build", *COMMON,
                   "--profile="+str((folder / "profile.gz").resolve()), "--output_groups=own_proofs"]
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
        if faulty:
            audit.need(code in (0, 1), ("unexpected exit", code))
            good = json.loads(gzip.decompress((self.out / "everysmallB.json.gz").read_bytes()))
            good = {name: digest for name, digest in good.items() if any(name.startswith(group+"/") for group in groups)}
            found = audit.noticed(good, audit.every_file(root, groups, some=True), log)
            audit.write(folder / "noticed.json", found)
            print(json.dumps(found, sort_keys=True)[:2000], flush=True)
            # Whether that is enough is for the report to say, which sees both faults of a branch.
            audit.remove(base)
            return
        audit.need(code == 0, ("unexpected exit", code))
        audit.usage(folder / "build.time", code)
        if measured:
            audit.write(folder / "outputs.json", audit.outputs(root, labels))
            print(json.dumps(audit.metrics(folder, labels), sort_keys=True), flush=True)
            self.point(tag, labels)
        elif tag.startswith("warm"):
            audit.warm(audit.events(folder))
        else:
            for label in labels:
                audit.fresh(audit.events(folder), "theorem", label)
            keep(self.out / f"every{tag}.json.gz", audit.every_file(root))

    def point(self, tag, labels):
        """Both compilers' files are still there after A1, so this can say where they differ."""
        other = {"A1": "B1"}.get(tag)
        if not other or not (self.out / other / "outputs.json").exists():
            return
        names = audit.different(*(audit.read(self.out / name / "outputs.json") for name in (tag, other)))
        a, b = (audit.output(self.tree(arm), self.base(arm)) for arm in "AB")
        audit.write(self.out / tag / "differences.json", {name: audit.first_difference(a / name, b / name) for name in names})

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
            if tag == audit.ORDER[-1] and audit.has_longer_check(self.out):
                print("The check took longer with the change in both pairs. Four more runs, without swap.", flush=True)
                stages.update(AGAIN)
                audit.write(self.out / "again.json", list(AGAIN))
        return all(value == "passed" for value in state.values())


def main():
    out = Path("times").resolve()
    words = sys.argv[1:]
    if words == ["check"]:
        check()
    elif len(words) == 3 and words[0] == "compilers" and words[2] in STAGES:
        compilers(Path(words[1]), words[2])
    elif len(words) == 2 and words[0] == "report" and words[1] in STAGES:
        stages = {**STAGES[words[1]], **(AGAIN if (out / "again.json").exists() else {})}
        result = audit.report(out, stages) if words[1] == "order" else audit.report_branches(out, stages, FAULTS)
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
