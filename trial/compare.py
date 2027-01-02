# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two fresh builds by the same compiler. Byte comparisons, without renaming a single declaration."""
import gzip
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reaches
import same
from steps import LABELS, commands, need

PROOF = re.compile(r"-crate-(needs|answers|proofs)(-|\.)")
STAMPED = (".contracts", ".contracts.below", ".contracts.layouts", ".contracts.records", ".theorem", ".typing")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checker_hash(folder):
    # Same framing and lexical order as bazel/hash_library.sh.
    files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.antt"))
    need("Tests.antt" in files and "Proofs/Tests.antt" in files, "no checker")
    data = b"".join((folder / f).read_bytes() + b"\0" for f in files)
    return digest(len(data).to_bytes(8, "little") + data).encode()


def stamped(data, expected):
    # A sliced crate's typing step, as for the whole library, says only that it passed.
    if not data or data == b"passed\n":
        return data
    head = re.match(rb"rattle [0-9a-f]{16} [a-z-]+\n", data)
    need(head, "unknown compiler stamp")
    i = head.end()
    start = i + 8 + int.from_bytes(data[i:i+8], "little")
    end = data.index(b"\0", start)
    matches = list(re.finditer(rb"(?m)^RattleChecker ([0-9a-f]{64}) ", data[start:end]))
    if not matches:
        return data
    need(len(matches) == 1 and matches[0][1] == expected, "wrong checker hash")
    k = start + matches[0].start(1)
    # Every other byte, including the compiler, file list, axioms and proof payload, must match.
    return data[:k] + b"<checked>" + data[k+64:]


def outputs(log):
    files, actions = {}, Counter()
    for event in commands(log):
        mnemonic, target = event.get("mnemonic"), event.get("targetLabel")
        if mnemonic not in ("RattleTheorem","RattleContracts","RattleTyping"):
            continue
        actions[mnemonic, target] += 1
        for f in event.get("actualOutputs", []):
            key = f["path"].split("/bin/",1)[-1]
            if not key.endswith(STAMPED + (".oantt",)):
                continue
            need(key not in files, "duplicate", key)
            files[key] = f["digest"]["hash"]
    for label in LABELS:
        stem = label[2:].replace(":", "/")
        for phase in ("Theorem","Contracts","Typing"):
            name = f"{stem}.{phase.lower()}"
            need(actions["Rattle"+phase, label] == 1 and name in files, "missing action", name)
        owned = [p for p in files if p.startswith(stem + ".theorem.cache/")]
        for kind in ("-crate-goals", "-crate-needs", "-crate-answers"):
            need(any(kind in p for p in owned), "missing family", stem, kind)
    return files, actions


def unpack(p, data):
    k = data.split(b"\n--@ kernel ",1)[1].split(b"\n",1)[0].decode()
    bad = []
    h, interface, items, shown, _ = same.checked(str(p), data, k, p.name[:-6], bad)
    need(not bad, "bad seal or checksum", p, bad[:3])
    return h, interface, items, shown


def compare_parts(a, b, key):
    # Includes every private item, whole statements and proof bodies, names, levels and rests-on.
    need(a[1:] == b[1:], "interface, kernel items or displayed hashes changed", key)
    volatile = {"seal","head","reads","saw","stands"}
    stable = [{k:v for k,v in x[0].items() if k not in volatile} for x in (a,b)]
    need(stable[0] == stable[1], "other header change", key)


def check_observed(a, b, roots):
    # Validate changed observations in the same build. Reads themselves are allowed to differ.
    for root, one, other in ((roots[0],a,b),(roots[1],b,a)):
        for line in set(one["saw"]) - set(other["saw"]):
            m, public, private = line.split()
            location = "compiler/front_logic.logic" if (root/"compiler/front_logic.logic"/(m+".oantt")).is_file() else "bazel/checked_logic.logic"
            path = root/location/(m+".oantt")
            owner = unpack(path, path.read_bytes())[0]
            exports = owner["exports"][0].split()
            need(owner["kernel"] == one["kernel"] and
                 all(x == "-" or x == exports[i] for i,x in enumerate((public,private))),
                 "wrong observation", m)


def signatures(roots):
    # The two edited modules and the end of the soundness proof.
    for mod,names in {
        "Tests": ("passes","refusal","Passes"),
        "Proofs.Tests": ("not_refused","passed"),
        "Proofs.Function": ("by_checker",),
    }.items():
        base = "RattleChecker." + mod
        paths = [r/"bazel/checked_logic.logic"/(base+".oantt") for r in roots]
        modules = [reaches.Module(p.read_bytes()).items() for p in paths]
        for name in names:
            key = base+"."+name
            types = [(x[key][0],reaches.statement(x[key]),x[key][4][-1]) for x in modules]
            need(types[0] == types[1], "changed checker theorem", key)
            print(key, digest(repr(types[0]).encode()))


def compare(pair,out):
    trees = [pair/a/"rattle" for a in "AC"]
    roots = [(t/"bazel-bin").resolve(strict=True) for t in trees]
    hashes = [checker_hash(t/"logic/checker/src") for t in trees]
    need(hashes[0] != hashes[1], "same checker")
    (x,ax),(y,ay) = [outputs(pair/f"{arm}.spawns") for arm in "AC"]
    need(x.keys() == y.keys() and ax == ay, "different actions or outputs", sorted(x.keys()^y.keys())[:5])
    stats = Counter()
    for key in sorted(x):
        paths = [r/key for r in roots]
        a,b = [p.read_bytes() for p in paths]
        need(digest(a) == x[key] and digest(b) == y[key], "changed since Bazel", key)
        if key.endswith(STAMPED):
            need(stamped(a,hashes[0]) == stamped(b,hashes[1]), "other stamped bytes differ", key)
            stats["stamped"] += 1
        elif a == b:
            stats["identical"] += 1
        else:
            need(".theorem.cache/" in key and PROOF.search(paths[0].name), "different question", key)
            left, right = unpack(paths[0], a), unpack(paths[1], b)
            compare_parts(left, right, key)
            check_observed(left[0], right[0], roots)
            stats["different proof reads"] += 1
    need(stats["identical"] > 0 and stats["stamped"] > 0, "empty comparison")
    signatures(roots)
    print("Compared all files", stats)
    (out/"compared.json.gz").write_bytes(gzip.compress(json.dumps([stats,x,y],sort_keys=True).encode()))


if __name__ == "__main__":
    compare(Path(sys.argv[1]),Path(sys.argv[2]))
