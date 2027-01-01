#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Three changes that make the helpers of the proofs shorter, as B, against their base, A. Two jobs on two machines.

order: `proof_terms` and then `resolve`, each in a command of its own, in four cold runs B1 A1 A2 B2. Swap and page cache are
emptied before each command, and the memory of the theorem's process is written down every second. What counts as a gain was
fixed before the run, in limits.json.

files: do both compilers write the same questions? That is every contract file and every generated module but the proofs
of `needs` and `answers`. The list of files is Bazel's own, its execution log, which has each output of each step with its
digest. A file's head names the compiler and the libraries of the logic with a hash each. Those hashes may differ where the
commits change the library, and nothing else may. Of `answers` the statements are compared. Then ten compilers with a
planted fault each: antt has to refuse the proof of at least one crate that has such a place. Last, the walk from all
goals and contracts through both logics, by reaches.py.

A and B prove the sources of the base, each with its own logic."""
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reaches  # noqa: E402
import watched  # noqa: E402

EXAMPLES = "//compiler/proving/proof-terms/tests/examples/"
RESOLVE, PROOF_TERMS = "//compiler/resolve:resolve", "//compiler/proving/proof-terms:proof_terms"
ORDERED = {"proof_terms": PROOF_TERMS, "resolve": RESOLVE}
TAGS = ("B1", "A1", "A2", "B2")
WIDE = (RESOLVE, PROOF_TERMS, "//compiler/backend/codegen/optimizing/passes/simplify:simplify")
# One of each kind of certificate, and the form that it has to have with the change.
KINDS = {
    EXAMPLES + "resources/locks:locks": ("locks", "old"),
    EXAMPLES + "resources/futures:futures": ("future", "old"),
    "//tests/programs/impl_trait/pipes:pipes": ("future", "old"),
    "//tests/programs/later/delays:delays": ("future", "old"),
    EXAMPLES + "resources/mixed:mixed": ("io", "new"),
    EXAMPLES + "resources/destructors:destructors": ("ended lifetimes", "new"),
}
# The crates in which the base's own change was compared, and one whose hidden types have a proof inside.
OTHERS = (EXAMPLES + "resources/opening:opening", "//tests/programs/levels/hidden:hidden",
          "//tests/programs/levels/linked:linked", EXAMPLES + "bounds/shared_defaults:shared_defaults",
          EXAMPLES + "pointers:pointers", EXAMPLES + "recursion/signed:signed", "//tests/prover/derives/trees:trees",
          "//tests/prover/derives/rings:rings")
SMALL = (*KINDS, *OTHERS)
PROGRAMS = ("//tests/programs/levels/linked:linked",)
CALLS = (EXAMPLES + "resources/mixed:mixed", EXAMPLES + "resources/destructors:destructors", EXAMPLES + "pointers:pointers")
# Where each fault has to be refused. None stands for crates in which B's proofs look up the depth.
FAULTS = {"type": CALLS, "bound": CALLS, "target": CALLS, "others": CALLS, "locks": (EXAMPLES + "resources/locks:locks",),
          "ended": (EXAMPLES + "resources/destructors:destructors",), "deeper": None, "shallower": None, "another": None, "twice": None}
REFUSED = re.compile(r"compiler bug: the proof generated for `([^`]+)` doesn't check")
LIMIT = 200 * 60
COMMON = watched.COMMON


def need(ok, *message):
    if not ok:
        raise ValueError(message)


def digest_of(file):
    with open(file, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(file, data):
    Path(file).write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


# ---- What a run wrote

def steps_of(log):
    """Each step in Bazel's execution log, one JSON value after the other. Each names all its inputs, so a log is too large to hold."""
    lines = []
    with log.open() as stream:
        for line in stream:
            if not line.startswith("}"):
                lines.append(line)
                continue
            yield json.loads("".join([*lines, "}"]))
            lines = [line[1:]]
    need(not "".join(lines).strip(), "a log that ends within a step")


def listed(log):
    """Path -> (step, digest) of every output in Bazel's execution log, the steps, and what they declare but didn't write. An empty
    folder is among those too, since the log names only files."""
    out, steps, missing = {}, Counter(), set()
    for step in steps_of(log):
        if step.get("exitCode", 0) or step.get("status"):
            continue
        need(not step.get("cacheHit"), "taken from a cache", step.get("targetLabel"))
        made = {f["path"]: f["digest"]["hash"] for f in step.get("actualOutputs", []) if "digest" in f}
        for name in step.get("listedOutputs", []):
            if name not in made and not any(p.startswith(name + "/") for p in made):
                missing.add(name.split("/bin/", 1)[-1])
        for name, digest in made.items():
            need(out.get(name, (None, digest))[1] == digest, "one output, two contents", name)
            out[name] = (step.get("mnemonic", ""), digest)
        steps[step.get("mnemonic", ""), step.get("targetLabel", "")] += 1
    need(out and steps, "an empty list")
    return out, steps, missing


HEAD = re.compile(rb"rattle ([0-9a-f]{16}) ([a-z-]+)\n")
LINE = re.compile(rb"([A-Za-z_][A-Za-z0-9_]*) ([0-9a-f]{64})((?: [^ \n]+)*)")
AXIOM = re.compile(rb"axiom: [^\n]+")


def taken_apart(data):
    """(compiler, library -> hash, axioms, digest of every other byte) of a file that the compiler stamped with its logic."""
    m = HEAD.match(data)
    need(m, "no head")
    start = m.end()
    size = int.from_bytes(data[start:start + 8], "little")
    versions = data[start:start + 8 + size]
    need(len(versions) == 8 + size, "versions")
    end = data.index(b"\0", start + 8 + size)
    libraries, axioms, rest = {}, [], [b"rattle COMPILER " + m[2] + b"\n", versions]
    for line in data[start + 8 + size:end].split(b"\n"):
        found = LINE.fullmatch(line)
        if found:
            need(found[1].decode() not in libraries and not axioms, "a library twice or after an axiom")
            libraries[found[1].decode()] = found[2].decode()
            rest.append(found[1] + b" HASH" + found[3] + b"\n")
        elif AXIOM.fullmatch(line):
            axioms.append(line.decode())
            rest.append(line + b"\n")
        else:
            need(not line, "a line of the head", line[:80])
    need(libraries, "no library")
    return m[1].decode(), libraries, axioms, hashlib.sha256(b"".join([*rest, data[end:]])).hexdigest()


STAMPED = (".contracts", ".contracts.below", ".contracts.layouts", ".contracts.records", ".theorem", ".typing")
PIECE = re.compile(r"-?'?\.piece'\d+")


def kind(path):
    """How a file is compared: stamped, question, answers, proof, or None for what is no proof file."""
    name = path.rsplit("/", 1)[1]
    if name.endswith(STAMPED):
        return "stamped"
    if not name.endswith(".oantt") or not re.search(r"\.(contracts|theorem|typing)\.cache/", path):
        return None
    if re.search(r"-crate-needs(-|\.)", name):
        return "proof"
    return "answers" if re.search(r"-crate-answers(-|\.)", name) else "question"


def statements(data):
    """name -> statement of each answer, without the numbers of the pieces that the proofs are in"""
    out = {}
    for name, item in reaches.Module(data).items().items():
        need(item[0] not in (1, 2), "a type among the answers", name)
        said = repr(reaches.statement(item))
        out[PIECE.sub("'.piece'", name)] = hashlib.sha256(PIECE.sub("'.piece'", said).encode()).hexdigest()
    return out


def read_run(root, log):
    """All that is compared of one run, from Bazel's list. Each file on the disk has to be the one in that list."""
    files, steps, missing = listed(log)
    need(root.name == "bin", "the folder of outputs", str(root))
    made = {k: {} for k in ("stamped", "question", "answers", "proof")}
    for path, (step, digest) in files.items():
        short = path.split("/bin/", 1)[-1]
        which = kind(short)
        if which is None:
            continue
        data = (root / short).read_bytes()
        need(hashlib.sha256(data).hexdigest() == digest, "another file than in Bazel's list", short)
        if which == "stamped" and data:
            made[which][short] = taken_apart(data)
        elif which == "answers":
            for name, said in statements(data).items():
                key = short.rsplit("/", 1)[0] + " " + name
                need(key not in made[which], "an answer twice", key)
                made[which][key] = said
        else:
            made[which][short] = digest
    return made, {" ".join(k): n for k, n in steps.items()}, sorted(missing)


def compared(a, b, changed, labels):
    """What differs that may not, and what was compared. `changed` has the libraries that the commits change."""
    bad = []
    (one, steps, missing), (two, others, lacking) = a, b
    if steps != others:
        bad.append(["other steps", sorted(steps.items() ^ others.items())[:20]])
    if missing != lacking:
        bad.append(["other outputs are missing", sorted(set(missing) ^ set(lacking))[:20]])
    # A program without tests of its own has an empty folder for them. Every other step of a proof has to have written something.
    bad += [["a step wrote nothing", name] for name in missing if re.search(r"\.(contracts|theorem|typing)(\.|$)", name) and ".tests." not in name]
    for label in labels:
        # A program's theorem checks its contracts too, so it has no step for them.
        for step in ("RattleTheorem",) if label in PROGRAMS else ("RattleContracts", "RattleTheorem", "RattleTyping"):
            if f"{step} {label}" not in steps:
                bad.append(["no such step", step, label])
    for which in ("question", "answers", "stamped"):
        x, y = one[which], two[which]
        if not x:
            bad.append(["nothing to compare", which])
        bad += [["only in one run", which, n] for n in sorted(x.keys() ^ y.keys())]
        for n in sorted(x.keys() & y.keys()):
            if which != "stamped" or not isinstance(x[n], tuple) or not isinstance(y[n], tuple):
                if x[n] != y[n]:
                    bad.append(["differs", which, n])
                continue
            (_, libraries, axioms, rest), (_, later, more, left) = x[n], y[n]
            if rest != left:
                bad.append(["differs after its head, or in it", n])
            if axioms != more:
                bad.append(["other axioms", n, axioms, more])
            odd = {k for k in libraries.keys() | later.keys() if libraries.get(k) != later.get(k)}
            if odd - set(changed):
                bad.append(["the hash of a library that didn't change", n, sorted(odd - set(changed))])
            if (set(changed) & libraries.keys()) - odd:
                bad.append(["the same hash for a library that changed", n, sorted((set(changed) & libraries.keys()) - odd)])
    made_by = [{v[0] for v in run["stamped"].values() if isinstance(v, tuple)} for run in (one, two)]
    bad += [["stamped by more than one compiler", sorted(names)] for names in made_by if len(names) != 1]
    if made_by[0] & made_by[1]:
        bad.append(["one compiler wrote both", sorted(made_by[0] & made_by[1])])
    counts = {which: len(one[which]) for which in one}
    counts["proofs that differ"] = sum(one["proof"].get(n) != two["proof"].get(n) for n in one["proof"].keys() | two["proof"].keys())
    return bad, counts


# ---- Which form a certificate has

def forms(data):
    """Counts (kind, form) of the certificates in a module of proofs, and the functions whose proofs look up the depth"""
    found, depth = Counter(), set()
    for name, item in reaches.Module(data).items().items():
        if name.endswith("-type-depth"):
            depth.add(name)
        if item[0] in (1, 2):
            continue
        nodes = item[4][2]
        for tag, fields in nodes:
            if tag != 9 or "described" not in (fields := dict(fields)):
                continue
            at = fields["described"]
            while nodes[at][0] == 7:
                at = nodes[at][1][0]
            new = nodes[at][0] == 1 and nodes[at][1][0].endswith(".described_at_once")
            ends = "dangling" in fields and nodes[fields["dangling"]][0] == 12 and not str(nodes[fields["dangling"]][1][1]).endswith("[]")
            what = ("io" if "io_described" in fields else "locks" if "changing_described" in fields else
                    "future" if "lasts" in fields else "ended lifetimes" if ends else "plain")
            empty = nodes[at][0] == 8 or nodes[at][0] == 9 and not nodes[at][1]
            found[what, "new" if new else "no callees" if empty else "old"] += 1
    return found, depth


# ---- What the four runs of a theorem say

def ordered(runs, written):
    """Each measure of B against A in both pairs. The rules of limits.json are applied to these numbers afterwards."""
    problems = [f"{tag} is missing" for tag in TAGS if tag not in runs or tag not in written]
    if problems:
        return dict(problems=problems)
    steps = {tag: {name: (row["elab_steps"], row["kernel_steps"]) for name, row in it["families"].items()} for tag, it in runs.items()}
    for arm in "AB":
        names = watched.different(written[arm + "1"], written[arm + "2"])
        problems += [f"two runs of {arm} wrote another {name}" for name in names[:20]]
        if steps[arm + "1"] != steps[arm + "2"]:
            problems.append(f"two runs of {arm} take other steps")
    if steps["A1"] == steps["B1"]:
        problems.append("the change changed no step")
    less = {name: [a - b for a, b in zip(steps["A1"].get(name, (0, 0)), steps["B1"].get(name, (0, 0)))] for name in steps["A1"].keys() | steps["B1"].keys()}
    keys = ("command_s", "check_s", "processor_s", "peak_mib", "elab_steps", "kernel_steps")
    return dict(problems=problems, steps_less_by_family={name: it for name, it in sorted(less.items()) if any(it)},
                mean={arm: {key: (runs[arm + "1"][key] + runs[arm + "2"][key]) / 2 for key in keys} for arm in "AB"},
                differences={key: watched.judge(*(runs[tag][key] for tag in ("A1", "B1", "B2", "A2"))) for key in keys})


# ---- The runs

class Runs:
    def __init__(self, pair, out):
        self.pair, self.out, self.deadline = pair, out, time.monotonic() + LIMIT

    def root(self, arm):
        root = (self.pair / arm / "rattle/bazel-bin").resolve(strict=True)
        need(root.is_relative_to((self.pair / ("base-" + arm)).resolve()), "wrong output folder")
        return root

    def build(self, tag, arm, labels, log=False, group="own_proofs", may_fail=False):
        folder = self.out / tag
        folder.mkdir()
        spawns = self.pair / f"{tag}.spawns.json"
        command = ["/usr/bin/time", "-o", str(folder / "build.time"), "-f", "%e,%U,%S,%M,%x", "bazelisk", "--ignore_all_rc_files", "--batch",
                   f"--output_base={self.pair / ('base-' + arm)}", "build", *COMMON, f"--profile={folder / 'profile.gz'}", f"--output_groups={group}"]
        if log:
            command.append(f"--execution_log_json_file={spawns}")
        left = self.deadline - time.monotonic()
        need(left > 60, "the time is over", tag)
        print(time.strftime("%H:%M:%S"), tag, *labels, flush=True)
        with (folder / "bazel.log").open("xb") as stream:
            code = subprocess.run([*command, *labels], cwd=self.pair / arm / "rattle", stdout=stream, stderr=subprocess.STDOUT, timeout=left).returncode
        if code:
            print("\n".join(s[:300] for s in (folder / "bazel.log").read_text(errors="replace").splitlines() if not s.startswith("proof-"))[-4000:], flush=True)
        need(code == 0 or may_fail and code == 1, "exit", code, tag)
        return spawns

    def order(self):
        """Every command proves one theorem. Two in one command once took more memory than the machine has."""
        watched.stays()
        runs, written = {crate: {} for crate in ORDERED}, {crate: {} for crate in ORDERED}
        try:
            for arm in "AB":
                for crate, label in ORDERED.items():
                    print(time.strftime("%H:%M:%S"), "warm", arm, crate, flush=True)
                    watched.build(self.pair, self.out / f"warm{arm}-{crate}", arm, label + ".tests", self.deadline)
            for tag in TAGS:
                arm, root = tag[0], self.root(tag[0])
                (self.out / tag).mkdir()
                for crate, label in ORDERED.items():
                    print(time.strftime("%H:%M:%S"), tag, crate, flush=True)
                    folder = self.out / tag / crate
                    watched.evict(root, label, self.pair / "retired")
                    watched.level()
                    watched.build(self.pair, folder, arm, label, self.deadline)
                    need(digest_of(root / "rattle") == digest_of(self.pair / arm / "rattle/build/rattle"), "Bazel used another compiler")
                    runs[crate][tag] = watched.measured(folder, label)
                    written[crate][tag] = watched.outputs(root, label)
                    (folder / "outputs.json.gz").write_bytes(gzip.compress(json.dumps(written[crate][tag], sort_keys=True).encode(), mtime=0))
                    print({k: v for k, v in runs[crate][tag].items() if k != "families"}, flush=True)
                # One log a run, as judge.py reads it.
                (self.out / tag / "bazel.log").write_bytes(b"".join((self.out / tag / crate / "bazel.log").read_bytes() for crate in ORDERED))
        except (OSError, ValueError, KeyError) as error:
            print("stopped:", type(error).__name__, error, flush=True)
        result = {crate: ordered(runs[crate], written[crate]) for crate in ORDERED}
        write(self.out / "comparison.json", dict(result, runs=runs))
        print(json.dumps(result, indent=1))
        return not any(it["problems"] for it in result.values())

    def files(self):
        changed = json.loads((self.out / "libraries.json").read_text())
        result, bad = {}, []
        runs = {}

        def part(name, labels):
            nonlocal bad
            for arm in "AB":
                log = self.build(name + arm, arm, labels, log=True, group="own_proofs" if name == "wide" else "crate_theorem")
                made, steps, missing = read_run(self.root(arm), log)
                log.unlink()
                runs[name + arm] = (made, steps, missing)
                (self.out / f"{name}{arm}.files.json.gz").write_bytes(gzip.compress(json.dumps([made, steps, missing], sort_keys=True).encode(), mtime=0))
            found, counts = compared(runs[name + "A"], runs[name + "B"], changed, labels)
            result[name] = counts
            bad += [[name, *x] for x in found]
            print(name, counts, len(found), "differences that may not be", found[:10], flush=True)
        part("small", SMALL)
        bad += self.kinds(result)
        bad += self.faults(result)
        part("wide", WIDE)
        result["problems"] = bad
        write(self.out / "result.json", result)
        bad += self.walk()
        write(self.out / "result.json", result)
        print(json.dumps(result, indent=1, ensure_ascii=False)[:20000])
        return not bad

    def proofs(self, label):
        folder = self.root("B") / (label[2:].replace(":", "/") + ".theorem.cache")
        found = [p for p in folder.rglob("*.oantt") if "-crate-needs" in p.name and not p.name.endswith(".decls.oantt")]
        return found

    def kinds(self, result):
        bad, table, self.deep = [], {}, {}
        for label in SMALL:
            count, depth = Counter(), set()
            for path in self.proofs(label):
                c, d = forms(path.read_bytes())
                count += c
                depth |= d
            table[label] = {" ".join(k): n for k, n in sorted(count.items())}
            self.deep[label] = len(depth)
            if label in KINDS and not count[KINDS[label]]:
                bad.append(["no certificate of this kind in this form", label, *KINDS[label]])
            wrong = [k for k in count if k[1] == ("new" if k[0] in ("locks", "future") else "old")]
            if wrong:
                bad.append(["a certificate in the other form", label, [" ".join(k) for k in wrong]])
        result["certificates"], result["functions that look up the depth"] = table, self.deep
        print(json.dumps(table, indent=1), self.deep, flush=True)
        return bad

    def faults(self, result):
        """Each faulty compiler stands in for B's for a while. Everything that it writes is made anew, since Bazel sees another compiler."""
        bad, table = [], {}
        place = self.pair / "B/rattle/build/rattle"
        right = self.pair / "right"
        shutil.copy2(place, right)
        deep = sorted((label for label in SMALL if self.deep[label]), key=lambda label: -self.deep[label])[:3]
        try:
            for name, labels in FAULTS.items():
                labels = list(labels or deep)
                if not labels:
                    bad.append(["no crate looks up the depth", name])
                    continue
                shutil.copy2(self.pair / ("fault-" + name), place)
                self.build("fault-" + name, "B", labels, group="crate_theorem", may_fail=True)
                text = (self.out / ("fault-" + name) / "bazel.log").read_text(errors="replace")
                failed = sorted(set(re.findall(r"(?m)^ERROR: .*?: Checking the (\w+) of (//\S+) failed", text)))
                refused = sorted(set(REFUSED.findall(text)))
                table[name] = {"crates": labels, "failed": failed, "proofs that antt refused": len(refused), "such as": refused[:5]}
                print(name, table[name], flush=True)
                if not refused or not any(step == "theorem" and label in labels for step, label in failed):
                    bad.append(["a planted fault that antt doesn't refuse", name])
        finally:
            shutil.copy2(right, place)
        result["faults"] = table
        # With the right compiler the same crates are accepted again.
        self.build("after-faults", "B", sorted({label for x in table.values() for label in x["crates"]}), group="crate_theorem")
        return bad

    def walk(self):
        """Crates of the compiler and programs for Linux have logics that differ in a few modules about the target, so both come first once."""
        also = ["RattleDescriptions.Linking.Finding.inherited_index", "RattleChecker.Generics.Evidence.relaxed_by"]
        folders = {str(p) for group in ("compiler", "library", "tests") for p in (self.root("B") / group).rglob("*.cache") if p.is_dir()}
        bad, front, linux = [], "compiler/front_logic.logic", "bazel/checked_linux_logic.logic"
        for first, second in ((front, linux), (linux, front)):
            before, after = (":".join(str(self.root(arm) / name) for name in (first, second)) for arm in "AB")
            out = self.out / f"reached-{first.split('/')[1]}.txt"
            command = [sys.executable, "-IB", str(HERE / "reaches.py"), "--before", before, "--after", after,
                       *[w for name in also for w in ("--also", name)], *sorted(folders)]
            left = self.deadline - time.monotonic()
            with out.open("w") as stream:
                try:
                    need(left > 60, "the time is over", "walk")
                    code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=left).returncode
                except (ValueError, subprocess.TimeoutExpired) as error:
                    bad.append(["the walk didn't end", first, str(error)[:200]])
                    continue
            text = out.read_text()
            print(text[:6000], flush=True)
            # Whether a definition that is reached has been proved equal is for the sheet to say, so that is no problem here.
            if code not in (0, 1) or not text.rstrip().endswith(("reaches a changed definition", "REACHED, see above")):
                bad.append(["the walk didn't end", first])
            if f"{also[0]} asked for | REACHED" not in text or f"{also[1]} asked for | not reached" not in text:
                bad.append(["the walk's own controls", first])
        return bad


def main():
    pair, work = Path(sys.argv[1]).resolve(), sys.argv[2]
    need(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled", "disposable runner of this repository only")
    runs = Runs(pair, Path("times").resolve())
    return 0 if {"order": runs.order, "files": runs.files}[work]() is not False else 1


if __name__ == "__main__":
    sys.exit(main())
