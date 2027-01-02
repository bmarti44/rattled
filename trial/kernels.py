# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Recheck complete theorem outputs. Include all checker modules with core, even the non-imported proofs."""
import gzip
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from steps import LABELS, commands, need


def instrument(tree):
    # Instrument only the antt-core CLI. It already decodes these counters in each successful reply.
    p = tree / "antt/crates/antt-core/src/direct.rs"
    source = p.read_text()
    start = "pub fn begin(how: &How) -> Result<(), Fell> {"
    old = "(0..4).try_for_each(|_| b.number::<u128>().map(drop))?;"
    need(source.count(start) == source.count(old) == 1, "unexpected CLI")
    source = source.replace(start, start + '\n        eprintln!("begin-check");')
    p.write_text(source.replace(old, r'''b.number::<u128>()?;
                    let steps = b.number::<u128>()?;
                    b.number::<u128>()?;
                    b.number::<u128>()?;
                    eprintln!("charge\t{tag}\t{steps}\t{name}");'''))


def modules(root, action, group):
    for file in action.get(group, []):
        src = file["path"]
        if "/bin/" not in src or not src.endswith(".oantt") or src.endswith(".decls.oantt"):
            continue
        path = root / src.split("/bin/", 1)[1]
        if path.parent.name not in ("records", "carried"):
            yield path.name[:-6], path, file["digest"]["hash"]


def inputs_for(root, sources, action, contracts, inputs, core):
    paths, own = {}, set()
    for group in ("inputs", "actualOutputs"):
        for name, p, sha in modules(root, action, group):
            if name in paths:
                need(paths[name][1] == sha, "ambiguous input", name)
            paths[name] = p, sha
            if group == "actualOutputs":
                own.add(name)
    need(any("-crate-needs" in m for m in own) and any("-crate-goals" in m for m in own),
         "no generated questions", inputs)
    # Contract packs supply some imports. Use only unambiguous standalone outputs from this arm.
    for name, versions in contracts.items():
        if len(versions) == 1:
            sha, path = next(iter(versions.items()))
            paths.setdefault(name, (path, sha))
    todo, seen = list(own), {}
    if core:
        checker = {"RattleChecker" if p.name == "Lib.antt" else
                   "RattleChecker." + ".".join(p.relative_to(sources).with_suffix("").parts)
                   for p in sources.rglob("*.antt")}
        need(len(checker) > 1 and "RattleChecker.Proofs.Tests" in checker, "no proof sources")
        todo.extend(sorted(checker))
    inputs.mkdir()
    while todo:
        name = todo.pop()
        if name in seen or name.startswith("Prim."):
            continue
        need(name in paths, "missing input", name)
        path, sha = paths[name]
        data = path.read_bytes()
        need(hashlib.sha256(data).hexdigest() == sha, "changed since Bazel", path)
        head = data.partition(b"\n--@ interface ")[0].decode().splitlines()
        need("--@ module " + name in head, "wrong name or missing module file", name)
        todo.extend(line.split()[2] for line in head if line.startswith(("--@ import ", "--@ saw ")))
        seen[name] = sha
        (inputs / path.name).symlink_to(path)
    return own, seen


def charges(log, own, required):
    # antt-core may restart a full session to open a body earlier, or use fewer threads.
    # Count only its final successful session. A failed run can never get here.
    begins = 0
    count, steps, met = Counter(), Counter(), set()
    with log.open() as stream:
        for line in stream:
            if line == "begin-check\n":
                begins += 1
                count.clear()
                steps.clear()
                met.clear()
            if not line.startswith("charge\t"):
                continue
            need(begins, "no session")
            _, tag, n, name = line.rstrip("\n").split("\t", 3)
            heads = name.split(".")
            kind = "imports"
            if name.startswith("RattleChecker."):
                kind = "checker"
            elif any(".".join(heads[:i]) in own for i in range(1,len(heads))):
                kind = "needs" if "-crate-needs" in name else "theorem"
            if name in required:
                met.add(name)
            count[kind] += 1
            steps[kind] += int(n)
    need(begins and all(steps[k] for k in ("imports", "theorem", "needs", "checker")),
         "empty charges", log, steps)
    need(required == met, "missing checker proofs", sorted(required - met))
    return dict(sessions=begins, questions=count, steps=steps,
                own_steps=steps["needs"] + steps["theorem"], witnessed=sorted(met))


def run(pair, out, arm):
    tree = pair / arm / "rattle"
    root, spawns = (tree / "bazel-bin").resolve(strict=True), pair / f"{arm}.spawns"
    contracts, seen = {}, set()
    for action in commands(spawns):
        if action.get("mnemonic") == "RattleContracts":
            for name,p,h in modules(root, action, "actualOutputs"):
                contracts.setdefault(name, {})[h] = p
    for action in commands(spawns):
        label = action.get("targetLabel")
        if action.get("mnemonic") != "RattleTheorem" or label not in LABELS:
            continue
        need(label not in seen, "duplicate theorem", label)
        seen.add(label)
        core = label == LABELS[0]
        target = arm + "-" + label.split(":")[-1]
        inputs = pair / ("inputs-" + target)
        own, files = inputs_for(root, tree/"logic/checker/src", action, contracts, inputs, core)
        raw = json.dumps([sorted(own),files], sort_keys=True).encode()
        (out / (target + ".inputs.gz")).write_bytes(gzip.compress(raw))
        required = set()
        if core:
            # Each sealed theorem has a declaration and a separate item with its proof.
            proofs = ["RattleChecker.Proofs.Function.by_checker", "RattleChecker.Proofs.Tests.not_refused"]
            if arm == "C":
                proofs.append("RattleChecker.Proofs.Tests.same_refusal")
            required.update(proofs)
            required.update(n + ".@unfolding" for n in proofs)
            required.add("RattleChecker.Tests.refusal")
        for kernel in ("new","proved"):
            log = pair / f"{target}-{kernel}.err"
            with log.open("xb") as err:
                # Same flags as rattle/bootstrap/recheck/session.sh.
                r = subprocess.run([str(pair / "core"), "--kernel", kernel, "-j", "4",
                                    "--step-limit", "400000000000", "--memory-limit", "256GiB",
                                    "--arena-nodes", "4000000000", "--allow-native-ext", "nat,char,string",
                                    "--allow-axioms", "Prim.Axiom.lem,Prim.Axiom.ac", str(inputs)],
                                   stdout=subprocess.PIPE, stderr=err)
            stdout = r.stdout.decode().splitlines()
            if r.returncode:
                with log.open() as stream:
                    print([x for x in stream if not x.startswith("charge\t")][-8:], stdout[-10:])
            need(r.returncode == 0 and "passed" in stdout and "kernel: " + kernel in stdout, target, kernel)
            after = {}
            for path in inputs.glob("*.oantt"):
                with path.open("rb") as f:
                    after[path.name[:-6]] = hashlib.file_digest(f,"sha256").hexdigest()
            need(after == files, "changed recheck input", target, kernel)
            stats = charges(log, own, required)
            print(target, kernel, stats, flush=True)
            (out / f"{target}-{kernel}.json").write_text(json.dumps(stats, indent=1))
            log.unlink()
    need(seen == set(LABELS), "not all three theorems", seen)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        instrument(Path(sys.argv[1]))
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
