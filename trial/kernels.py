# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Recheck complete theorem outputs. Include all checker modules with core, even the non-imported proofs."""

import gzip
import hashlib
import json
import re
import subprocess
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from steps import LABELS, NUMBERED, commands, need

TESTS = "//logic/checker/tests:tests"


def instrument(tree):
    # Instrument only the antt-core CLI. It already decodes these counters in each successful reply.
    p = tree / "antt/crates/antt-core/src/direct.rs"
    source = p.read_text()
    start = "pub fn begin(how: &How) -> Result<(), Fell> {"
    old = "(0..4).try_for_each(|_| b.number::<u128>().map(drop))?;"
    need(source.count(start) == source.count(old) == 1, "unexpected CLI")
    source = source.replace(start, start + '\n        eprintln!("begin-check");')
    p.write_text(
        source.replace(
            old,
            r"""b.number::<u128>()?;
                    let steps = b.number::<u128>()?;
                    b.number::<u128>()?;
                    b.number::<u128>()?;
                    eprintln!("charge\t{tag}\t{steps}\t{name}");""",
        )
    )


def modules(root, action, group):
    """Each checked module among these files of a step, as (its folder, its name), with the path and Bazel's digest"""
    for file in action.get(group, []):
        src = file["path"]
        if "/bin/" not in src or not src.endswith(".oantt") or src.endswith(".decls.oantt"):
            continue
        path = root / src.split("/bin/", 1)[1]
        folder, name = path.parent, path.name[:-6]
        if folder.name in ("records", "carried"):
            continue
        if folder.name == "long":
            # antt names such a file by the hash of a name that is too long for one.
            folder, name = folder.parent, re.search(rb"(?m)^--@ module (.+)$", path.read_bytes())[1].decode()
        yield (folder, name), path, file["digest"]["hash"]


def place(files, where, folder, name):
    """The file that an import of this module means, in a module of this folder.

    A step has the modules that it checked itself in its own folder. So that is asked first, and then the one content that
    the logic or the steps before it have. A module named X-'-' is a slice: each step that reads X's contracts writes one for
    itself, and it has no items, only imports of the pieces that the step needs. So one lies in many folders with other lines
    each time, and only that of the importing module's own folder counts."""
    if (folder, name) in files:
        return folder, name
    need(not name.endswith("-'-'"), "a slice that isn't in the folder of its step", name, folder.name)
    others = sorted(where.get(name, ()))
    need(others, "missing input", name, folder.name)
    need(len({files[it, name][1] for it in others}) == 1, "one module, several contents", name, [it.name for it in others])
    return others[0], name


def gather(root, files, start, inputs):
    """Links all that the kernels have to read for these modules: they and all that they import, however far down. `files` has
    every module that there is, each with the digest in Bazel's list. Returns the digest of each link."""
    where, todo, seen = {}, sorted(start), set()
    for folder, name in files:
        where.setdefault(name, set()).add(folder)
    inputs.mkdir()
    listed, digests = {}, {}
    while todo:
        at = todo.pop()
        if at in seen:
            continue
        seen.add(at)
        folder, name = at = place(files, where, *at)
        path, sha = files[at]
        data = path.read_bytes()
        need(hashlib.sha256(data).hexdigest() == sha, "changed since Bazel", path)
        head = data.partition(b"\n--@ interface ")[0].decode().splitlines()
        need("--@ module " + name in head, "wrong name or missing module file", name)
        for line in head:
            if line.startswith(("--@ import ", "--@ saw ")) and not (it := line.split()[2]).startswith("Prim."):
                todo.append((folder, it))
        its = listed.setdefault(name, {})
        if sha in its:
            continue
        # antt-core goes by the name in the file, so here each gets its own. It takes a second file of a module only if that
        # has the same items, and counts it.
        its[sha] = str(folder.relative_to(root))
        link = f"{path.name[:-6]}.{len(its)}.oantt"
        (inputs / link).symlink_to(path)
        digests[link] = sha
    several = {name: len(its) for name, its in listed.items() if len(its) > 1}
    print("Gathered", len(digests), "files of", len(listed), "modules. Those with several:", several, flush=True)
    return digests


def inputs_for(root, sources, action, files, inputs, core):
    """What one theorem's step wrote and all that this rests on, and for core the checker with its proofs. `files` has every
    module of the arm's logic and contracts. Returns the names of the step's own modules, and the digest of each link."""
    files, own = dict(files), set()
    for group in ("inputs", "actualOutputs"):
        for at, path, sha in modules(root, action, group):
            need(files.setdefault(at, (path, sha)) == (path, sha), "one file, several contents", *at)
            if group == "actualOutputs":
                own.add(at)
    names, start = {name for _, name in own}, set(own)
    need(any("-crate-needs" in m for m in names) and any("-crate-goals" in m for m in names), "no generated questions", inputs)
    if core:
        checker = {
            "RattleChecker" if p.name == "Lib.antt" else "RattleChecker." + ".".join(p.relative_to(sources).with_suffix("").parts)
            for p in sources.rglob("*.antt")
        }
        need(len(checker) > 1 and "RattleChecker.Proofs.Tests" in checker, "no proof sources")
        start |= {(root, name) for name in checker}
    return names, gather(root, files, start, inputs)


def charges(log, own, required, kinds=("imports", "theorem", "needs", "checker")):
    # antt-core may restart a full session to open a body earlier, or use fewer threads.
    # Count only its final successful session. A failed run can never get here.
    begins = 0
    count, steps, each, met = Counter(), Counter(), Counter(), set()
    with log.open() as stream:
        for line in stream:
            if line == "begin-check\n":
                begins += 1
                count.clear()
                steps.clear()
                each.clear()
                met.clear()
            if not line.startswith("charge\t"):
                continue
            need(begins, "no session")
            _, _, n, name = line.rstrip("\n").split("\t", 3)
            heads = name.split(".")
            kind = "imports"
            if name.startswith("RattleChecker."):
                kind = "checker"
            elif any(".".join(heads[:i]) in own for i in range(1, len(heads))):
                kind = "needs" if "-crate-needs" in name else "theorem"
            if name in required:
                met.add(name)
            count[kind] += 1
            steps[kind] += int(n)
            if kind == "theorem" and "needs" not in kinds:
                each[name] += int(n)
    need(begins and all(steps[k] for k in kinds), "empty charges", log, steps)
    need(required == met, "missing checker proofs", sorted(required - met))
    own_steps = steps["needs"] + steps["theorem"]
    return dict(sessions=begins, questions=count, steps=steps, own_steps=own_steps, witnessed=sorted(met), each=each)


def recheck(pair, out, target, kernel, inputs, own, digests, required, *kinds):
    log = pair / f"{target}-{kernel}.err"
    began = time.monotonic()
    with log.open("xb") as err:
        # Same flags as rattle/bootstrap/recheck/session.sh.
        command = [str(pair / "core"), "--kernel", kernel, "-j", "4"]
        command += ["--step-limit", "400000000000", "--memory-limit", "256GiB"]
        command += ["--arena-nodes", "4000000000", "--allow-native-ext", "nat,char,string"]
        command += ["--allow-axioms", "Prim.Axiom.lem,Prim.Axiom.ac", str(inputs)]
        r = subprocess.run(command, stdout=subprocess.PIPE, stderr=err)
    stdout = r.stdout.decode().splitlines()
    (out / f"{target}-{kernel}.said").write_text("\n".join(line[:2000] for line in stdout[:50]) + "\n")
    if r.returncode:
        with log.open() as stream:
            print([x[:2000] for x in stream if not x.startswith("charge\t")][-8:], stdout[-10:])
    need(r.returncode == 0 and "passed" in stdout and "kernel: " + kernel in stdout, target, kernel, r.returncode)
    after = {}
    for path in inputs.glob("*.oantt"):
        with path.open("rb") as f:
            after[path.name] = hashlib.file_digest(f, "sha256").hexdigest()
    need(after == digests, "changed recheck input", target, kernel)
    stats = charges(log, own, required, *kinds)
    stats["seconds"] = round(time.monotonic() - began)
    print(target, kernel, {k: v for k, v in stats.items() if k != "each"}, flush=True)
    (out / f"{target}-{kernel}.json").write_text(json.dumps(stats, indent=1))
    log.unlink()


def refusals(pair, out, arm):
    """Both kernels on the checker's own tests, which have each numbered refusal as a theorem, with the steps of each"""
    root = (pair / arm / "rattle/bazel-bin").resolve(strict=True)
    files, own = {}, set()
    for log in (f"{arm}.spawns", f"{arm}.tests.spawns"):
        for action in commands(pair / log):
            if action.get("mnemonic") == "AnttCheck":
                for at, path, sha in modules(root, action, "actualOutputs"):
                    need(files.setdefault(at, (path, sha)) == (path, sha), "one file, several contents", *at)
                    if action["targetLabel"] == TESTS:
                        own.add(at)
    need(own, "no tests of the checker")
    inputs, target = pair / f"inputs-{arm}-tests", f"{arm}-tests"
    digests = gather(root, files, own, inputs)
    required = {f"RattleCheckerTests.Refusals.{it}" for it in NUMBERED}
    for kernel in ("new", "proved"):
        recheck(pair, out, target, kernel, inputs, {name for _, name in own}, digests, required, ("imports", "theorem", "checker"))


def run(pair, out, arm, labels=LABELS):
    """Both kernels on each theorem. One that fails doesn't stop the others, but the end is an error."""
    tree = pair / arm / "rattle"
    root, spawns = (tree / "bazel-bin").resolve(strict=True), pair / f"{arm}.spawns"
    files, theorems, failed = {}, {}, []
    for action in commands(spawns):
        if action.get("mnemonic") in ("RattleContracts", "RattleLogic"):
            for at, path, sha in modules(root, action, "actualOutputs"):
                need(files.setdefault(at, (path, sha)) == (path, sha), "one file, several contents", *at)
        label = action.get("targetLabel")
        if action.get("mnemonic") == "RattleTheorem" and label in labels:
            need(label not in theorems, "duplicate theorem", label)
            theorems[label] = action
    need(theorems.keys() == set(labels), "not all theorems", sorted(theorems))
    for label in labels:
        core = label == LABELS[0]
        target = arm + "-" + label.split(":")[-1]
        inputs, required = pair / ("inputs-" + target), set()
        if core:
            # Each sealed theorem has a declaration and a separate item with its proof.
            proofs = ["RattleChecker.Proofs.Function.by_checker", "RattleChecker.Proofs.Tests.not_refused"]
            if arm == "C":
                proofs.append("RattleChecker.Proofs.Tests.same_refusal")
            required.update(proofs)
            required.update(n + ".@unfolding" for n in proofs)
            required.add("RattleChecker.Tests.refusal")
        try:
            own, digests = inputs_for(root, tree / "logic/checker/src", theorems[label], files, inputs, core)
        except (ValueError, OSError):
            traceback.print_exc()
            failed.append(f"{target}: its inputs")
            continue
        raw = json.dumps([sorted(own), digests], sort_keys=True).encode()
        (out / (target + ".inputs.gz")).write_bytes(gzip.compress(raw))
        for kernel in ("new", "proved"):
            try:
                recheck(pair, out, target, kernel, inputs, own, digests, required)
            except (ValueError, OSError):
                traceback.print_exc()
                failed.append(f"{target}: {kernel}")
    if failed:
        sys.exit(f"error: failed: {', '.join(failed)}")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        instrument(Path(sys.argv[1]))
    elif sys.argv[4:] == ["tests"]:
        refusals(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
