#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Three changes that make the helpers of the proofs shorter, as B, against their base, A. Each job has a machine of its own.

small, resolve, simplify, proof_terms: do both compilers write the same questions? That is every contract file and every module
but the proofs of `needs` and `answers`. `small` has 15 small crates, each of the others one large one. The list of files is
Bazel's own, its execution log, which has each output of each step with its digest. The list has to fit the disk, and each module
that another one imports has to be there, so that what both runs lack is noticed too. What is read later, here or by walk.py on
the modules that each of these jobs uploads, is the file of that list, by its digest.

Two files with other bytes are read, since these may differ and nothing else may:
- The hash of the compiler, and those of the libraries that the commits change, at the start of a contract file.
- In antt's records in such a file, the hashes of what a check read and wrote (`RECORD`).
- In a module, what its head says of the file and of the check that made it (`OF_THE_CHECK`), and the number of a piece of
  `needs` or `answers` in a name, since shorter proofs are divided in another way (`Written.plain`).
- The numbers in the name of a sum over many variants (`SUM`). They count the expressions of a proof, and B makes more. Each such
  name is compared with a hash of its definition in their place, and how many sums have one hash is compared too.
- In a module that a contract file carries, hashes, if the hash of all that a reader can see of it is the same (`carried`).
Of `answers` the statements are compared, and of a proof written by hand too, if its body isn't the same. Each definition in
`needs` that a statement names, there or in any question, is compared in full, and so are those that it names. All that differs
in an allowed way is named in result.json.

faults: ten compilers with a planted fault each. antt has to refuse, in its own words, the proof of a crate that has such a
place. Before and after them the right compiler has to prove the same crates.

Run 53261684176 had the faults, and resolve and simplify without the rule for sums. It was red: `small` stopped at a file without
a head (`says_little`), the names of sums differed, and proof_terms ran out of time. It also never looked at a goal that only a
proof written by hand answers. So the large crates are read on all processors now, each on a machine of its own, and each family
is written down as soon as it's compared. This run doesn't start the faults. What no statement leads to isn't compared.

The times were the job `order` of run 53230446810. Its job `files` stopped at the first list, at the one output that lies in
no folder: Bazel's copy of the compiler.

A and B prove the sources of the base, each with its own logic, and trial/ended."""

import gzip
import hashlib
import json
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reaches  # noqa: E402
import walk  # noqa: E402

EXAMPLES = "//compiler/proving/proof-terms/tests/examples/"
WIDE = {
    "resolve": ("//compiler/resolve:resolve",),
    "simplify": ("//compiler/backend/codegen/optimizing/passes/simplify:simplify",),
    "proof_terms": ("//compiler/proving/proof-terms:proof_terms",),
}
# Our own, from trial/ended: a drop that calls something, and has a lifetime that may have ended. None of the others has one.
ENDED = EXAMPLES + "resources/ended:ended"
# One of each kind of certificate, and the form that it has to have with the change.
KINDS = {
    EXAMPLES + "resources/locks:locks": ("locks", "old"),
    EXAMPLES + "resources/futures:futures": ("future", "old"),
    "//tests/programs/impl_trait/pipes:pipes": ("future", "old"),
    "//tests/programs/later/delays:delays": ("future", "old"),
    EXAMPLES + "resources/mixed:mixed": ("io", "new"),
    ENDED: ("ended lifetimes", "new"),
}
# The crates in which the base's own change was compared, and one whose hidden types have a proof inside.
OTHERS = (
    EXAMPLES + "resources/destructors:destructors",
    EXAMPLES + "resources/opening:opening",
    "//tests/programs/levels/hidden:hidden",
    "//tests/programs/levels/linked:linked",
    EXAMPLES + "bounds/shared_defaults:shared_defaults",
    EXAMPLES + "pointers:pointers",
    EXAMPLES + "recursion/signed:signed",
    "//tests/prover/derives/trees:trees",
    "//tests/prover/derives/rings:rings",
)
SMALL = (*KINDS, *OTHERS)
PROGRAMS = ("//tests/programs/levels/linked:linked",)
CALLS = (EXAMPLES + "resources/mixed:mixed", EXAMPLES + "resources/destructors:destructors", EXAMPLES + "pointers:pointers")
# Where each fault has to be refused. None stands for crates in which B's proofs look up the depth. The callees of `pointers`
# have no bounds that a proof could lack. `ended` counts every lifetime as ended: antt can see that only where a callee's row names
# one of the function's own. When the proof left out a lifetime that has ended, antt had nothing to refuse: no row here names such
# a one, nor does any in the proofs of `core` and `alloc`.
FAULTS = {
    "type": CALLS,
    "bound": CALLS[:2],
    "target": CALLS,
    "others": CALLS,
    "locks": (EXAMPLES + "resources/locks:locks",),
    "ended": (EXAMPLES + "bounds/shared_defaults:shared_defaults",),
    "deeper": None,
    "shallower": None,
    "another": None,
    "twice": None,
}
# Which certificates a fault changes, by the kind and form that `forms` counts. The others change how the depth is looked up.
TOUCHES = {
    "type": (None, "new"),
    "bound": (None, "new"),
    "target": (None, "new"),
    "others": (None, "new"),
    "locks": ("locks", "old"),
    "ended": (None, "new"),
}
# compiler/cli/rattle/src/sources.rt writes this, and a few lines later what antt says.
REFUSED = re.compile(
    r"error: compiler bug: the proof generated for `([^`]+)` doesn't check, (?:(?!\nerror: )[\s\S])*?\n *antt says: ([^\n]+)"
)
LIMIT = 115 * 60
COMMON = [
    "--keep_going",
    "--jobs=4",
    "--define=checked=off",
    "--define=proof_times=on",
    "--repo_contents_cache=",
    "--disk_cache=",
    "--remote_cache=",
    "--remote_executor=",
    "--lockfile_mode=error",
    "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false",
    "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped",
    "--noshow_loading_progress",
    "--noshow_progress",
    "--color=no",
    "--curses=no",
    "--experimental_ui_max_stdouterr_bytes=33554432",
]


def need(ok, *message):
    if not ok:
        raise ValueError(message)


def digest_of(file):
    with open(file, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(file, data):
    Path(file).write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def pack(file, data):
    Path(file).write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))


# ---- What a run wrote


def steps_of(log):
    """Each step in Bazel's execution log, one JSON value after the other. Each names all its inputs, so a log is too large to
    hold."""
    lines = []
    with log.open() as stream:
        for line in stream:
            if not line.startswith("}"):
                lines.append(line)
                continue
            yield json.loads("".join([*lines, "}"]))
            lines = [line[1:]]
    need(not "".join(lines).strip(), "a log that ends within a step")


def within(path):
    return path.split("/bin/", 1)[-1]


def listed(log):
    """Each step in Bazel's execution log that ended well: the logic that it was given, what it declares, and the digest of each
    file that it wrote"""
    steps, seen, roots = [], {}, set()
    for step in steps_of(log):
        if step.get("exitCode", 0) or step.get("status"):
            continue
        need(not step.get("cacheHit"), "taken from a cache", step.get("targetLabel"))
        roots |= {f["path"].split("/bin/")[0] for f in step.get("actualOutputs", [])}
        made = {within(f["path"]): f["digest"]["hash"] for f in step.get("actualOutputs", []) if "digest" in f}
        for name, digest in made.items():
            need(seen.setdefault(name, digest) == digest, "one output, two contents", name)
        words = step.get("commandArgs", [])
        logic = [within(after) for word, after in zip(words, words[1:]) if word == "--checked-logic"]
        steps.append(
            dict(
                step=step.get("mnemonic", ""),
                label=step.get("targetLabel", ""),
                logic=logic[0] if logic else None,
                declared=sorted(map(within, step.get("listedOutputs", []))),
                made=made,
            )
        )
    need(steps and seen, "an empty list")
    need(len(roots) == 1, "outputs in several folders", *sorted(roots))
    return steps


def spread(work, items):
    """What `work` gives for each item, in their order, on all processors. Each process begins with all that is here now."""
    if len(items) < 9:
        return [work(it) for it in items]
    with ProcessPoolExecutor(os.cpu_count(), multiprocessing.get_context("fork"), begin, (work,)) as pool:
        return list(pool.map(one_of, items))


def begin(work):
    global working
    working = work


def one_of(item):
    return working(item)


# A sum over more than 16 variants of an enum is a definition of its own, with a lemma. Its name has the numbers of two or three
# expressions in the function's proof, and each expression that is made before these shifts them. Nothing else has such a name:
# proof-terms/src/flow/variant_sums.rt, `named_variants` and `numbered_ways`.
NUMBERS = re.compile(rb"-(?:variants-\d+-\d|numbered-\d+-\d+-\d)")
SUM = re.compile(r"(\.(?:@\{)?)([^.@{}]+-(?:variants(?:-\d+){2}|numbered(?:-\d+){3})(?:-lemma)?)(\}?(?:\.@.*)?)")
PI = 5  # a function type among antt's terms
# What stands there instead: the hash of the definition.
HASHED = re.compile(r"-(?:variants|numbered)-[0-9a-f]{64}")


def sum_in(item):
    """The name of a sum, or of its lemma, in the name of an item, with what is before and behind it"""
    if not NUMBERS.search(item.encode()):
        return None
    m = SUM.fullmatch(item)
    need(m, "a name almost like that of a sum", item)
    return m[1], m[2], m[3]


def is_sum(name, its):
    """Whether its items are what the compiler writes under such a name: one plain definition of a type for each `this-value`,
    and for each `number` if it's numbered. A lemma names its sum, which may stand in another piece."""
    named = {fields[0] for _, _, nodes, _, _ in its for tag, fields in nodes if tag in reaches.REFERENCES}
    if name.endswith("-lemma"):
        return any(it.rpartition(".")[2] == name.rpartition(".")[2].removesuffix("-lemma") for it in named)
    (more, first, nodes, last, _), *others = its
    binders = [fields[0] for tag, fields in nodes[: last[0] + 1] if tag == PI]
    wanted = ["this-value", "number"] if "-numbered-" in name else ["this-value"]
    return not others and more == "." and first[0] == 0 and name not in named and [it for it in binders if it in wanted] == wanted


def unnumbered(name, digest):
    return re.sub(r"(-variants|-numbered)(?:-\d+)+(-lemma)?$", rf"\1-{digest}\2", name)


class Written:
    """All that Bazel lists for one compiler, over several commands. What is read through this is the file of the list, or an
    error."""

    def __init__(self, root):
        need(root.name == "bin", "the folder of outputs", str(root))
        self.root, self.digests, self.folders = root, {}, {}
        # (folder, name without what may differ) -> names, and folder -> name of a sum -> hash of its definition
        self.names, self.sums = {}, {}

    def add(self, steps):
        """Returns what the steps declare but didn't write. An empty folder is among that, since the list names only files.
        Otherwise the disk has to have what the list has."""
        missing = []
        for step in steps:
            there = {}
            for name in step["declared"]:
                place = self.root / name
                found = [p for p in place.rglob("*") if not p.is_dir()] if place.is_dir() else [place] if place.exists() else []
                there.update((str(p.relative_to(self.root)), digest_of(p)) for p in found)
                if not found:
                    missing.append(name)
            other = sorted({name for name, _ in there.items() ^ step["made"].items()})
            need(not other, "the disk and Bazel's list differ", step["step"], step["label"], len(other), *other[:9])
            for name, digest in step["made"].items():
                need(self.digests.setdefault(name, digest) == digest, "made again, and differently", name)
                folder, _, file = name.rpartition("/")
                if file.endswith(".oantt") and folder.endswith((".cache", ".logic")):
                    self.folders.setdefault(folder, dict(logic=step["logic"], modules={}))["modules"][file[:-6]] = digest
        return sorted(missing)

    def read(self, name):
        digest, data = self.digests[name], (self.root / name).read_bytes()
        need(hashlib.sha256(data).hexdigest() == digest, "another file than in Bazel's list", name)
        return data

    def proof_of(self, folder, name):
        """The module that has this name, if it is one of `needs` or `answers` in the same folder"""
        modules = self.folders[folder]["modules"]
        while name := name.rpartition(".")[0]:
            if name in modules:
                return name if kind(f"{folder}/{name}.oantt") in ("proof", "answers") else None
        return None

    def plain(self, folder, module, name):
        """The name without the number of its piece, and that of a sum with the hash of its definition. No other two names may
        become one. How many sums have one name is compared."""
        item = name[len(module) :]
        if its := sum_in(item):
            before, base, after = its
            if folder not in self.sums:
                self.find_sums(folder)
            need(f"{module}.{base}" in self.sums[folder], "a sum without its definition", folder, name)
            item = before + unnumbered(base, self.sums[folder][f"{module}.{base}"]) + after
        short = PIECE.sub("", module) + item
        self.meet({(folder, short): {name}})
        return short

    def meet(self, names):
        for (folder, short), its in names.items():
            there = self.names.setdefault((folder, short), set())
            there |= its
            need(len(there) == 1 or HASHED.search(short), "a name in two pieces", folder, short)

    def find_sums(self, folder):
        """Reads the definition of each sum in this folder's proofs, and hashes them from the bottom up"""
        found, done = {}, self.sums.setdefault(folder, {})

        def sums_of(module):
            data = self.read(f"{folder}/{module}.oantt")
            named = ((sum_in(name[len(module) :]), says) for name, *says in items_of(data)) if NUMBERS.search(data) else ()
            return [(f"{module}.{its[1]}", (its[0] + its[2], *says)) for its, says in named if its]

        for some in spread(sums_of, [it for it in self.folders[folder]["modules"] if kind(f"{folder}/{it}.oantt") == "proof"]):
            for name, said in some:
                found.setdefault(name, []).append(said)

        def of(name, above=()):
            need(name not in above, "sums that name each other", folder, name)
            need(name in found, "a sum without its definition", folder, name)
            if name not in done:
                need(is_sum(name, found[name]), "a name like that of a sum, for something else", folder, name)

                def plain(it):
                    if it == name or not isinstance(it, str) or not (module := self.proof_of(folder, it)):
                        return "ITSELF" if it == name else it
                    if its := sum_in(it[len(module) :]):
                        base = f"{module}.{its[1]}"
                        return its[0] + ("ITSELF" if base == name else unnumbered(base, of(base, (*above, name)))) + its[2]
                    return PIECE.sub("", module) + it[len(module) :]

                done[name] = hashlib.sha256(repr([(more, hashed(says, plain)) for more, *says in found[name]]).encode()).hexdigest()
            return done[name]

        for name in found:
            of(name)


# The families of modules that a crate's steps write at the least, each as one module or as pieces.
FAMILIES = {
    "contracts": ("contracts", "descriptions", "mir", "types"),
    "typing": ("crate-typing",),
    "theorem": ("crate-goals", "crate-contracts", "crate-theorems", "crate-answers", "crate-needs"),
}


def incomplete(written, steps, labels):
    """What has to be there, whatever the other run has: each family of these crates, and each module that one of these steps'
    imports or looked at"""
    bad = []
    for label in labels:
        stem, crate = label[2:].replace(":", "/"), label.split(":")[1]
        # A program's theorem checks its contracts too, and its verdict would check the types.
        own = {"theorem": FAMILIES["contracts"] + FAMILIES["theorem"]} if label in PROGRAMS else FAMILIES
        for folder, families in ((f"{stem}.{step}.cache", it) for step, it in own.items()):
            modules = written.folders.get(folder, dict(modules=()))["modules"]
            bad += [
                ["no module of this family", folder, it]
                for it in families
                if not any(re.fullmatch(rf"Rattle-{crate}-{it}(-?'?(\.piece'[\d_]+)?)?", m) for m in modules)
            ]
    where = walk.places(written.folders)
    for name in sorted(name for step in steps for name in step["made"]):
        folder, _, file = name.rpartition("/")
        if folder.endswith(".cache") and file.endswith(".oantt"):
            head = written.read(name).partition(b"\n--@ body ")[0].decode()
            bad += [
                ["a module that another one imports is in no place, or in several", name, it]
                for it in re.findall(r"(?m)^--@ (?:import|saw) (\S+) ", head)
                if not it.startswith("Prim") and len(walk.place(written.folders, where, folder, it)) != 1
            ]
    return bad


HEAD = re.compile(rb"rattle ([0-9a-f]{16}) ([a-z-]+)\n")
LINE = re.compile(rb"([A-Za-z_][A-Za-z0-9_]*) ([0-9a-f]{64})((?: [^ \n]+)*)")
AXIOM = re.compile(rb"axiom: [^\n]+")


# One line of antt's records (antt-facade/src/records.rs), which may have hashes of what the check read and wrote.
RECORD = re.compile(
    rb'\{"checked":\[[^\]]*\],"lines":\{[^}]*\},"read":\[(?:"[0-9a-f]{64}",?)*\],"root":"[^"]*","wrote":"[0-9a-f]{64}"\}\n'
)
READ_OR_WROTE = re.compile(rb'"(the folders sha256:)?[0-9a-f]{64}"')


def taken_apart(data, has_interface):
    """A file that the compiler stamped with its logic: who wrote it, library -> hash, its axioms, the digest of every other
    byte, and the modules that its interface carries"""
    m = HEAD.match(data)
    need(m, "no head")
    start = m.end()
    size = int.from_bytes(data[start : start + 8], "little")
    versions = data[start : start + 8 + size]
    need(len(versions) == 8 + size, "versions")
    end = data.index(b"\0", start + 8 + size)
    libraries, axioms, rest = {}, [], [b"rattle COMPILER " + m[2] + b"\n", versions]
    for line in data[start + 8 + size : end].splitlines(keepends=True):
        need(line.endswith(b"\n"), "a line of the head without its end", line[:80])
        line = line[:-1]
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
            rest.append(b"\n")
    need(libraries, "no library")
    value, words, modules = carried(data[end:]) if has_interface else (data[end:], b"", {})
    # The value ends with a checksum of itself.
    need(len(value) > 8, "no value")
    rest += [RECORD.sub(lambda it: READ_OR_WROTE.sub(rb'"\1HASH"', it[0]), value[:-8]), b"\0", words]
    return dict(
        compiler=m[1].decode(), libraries=libraries, axioms=axioms, rest=hashlib.sha256(b"".join(rest)).hexdigest(), carried=modules
    )


def carried(data):
    """The interface at the end, as `encode_interface` in antt-facade/src/interface.rs writes it. Returns what is before it
    without the checksum that ties the two, the interface's first words, and for each module in it (the head, length) and the
    digest. The hashes in such a module rest on the logic's own proofs. Its head has the hash of all that a reader can see."""
    size = int.from_bytes(data[-8:], "little")
    at = len(data) - 8 - size
    need(size > 64 and at > 25 and data[at - 25 : at - 8] == b"\x10" + data[at : at + 16], "no interface at the end")
    start = at + 32
    body = start + int(data[at + 16 : start], 16)
    head = data[start:body]
    i = head.index(b"\0") + 1
    words, modules = head[:i], {}

    def number():
        nonlocal i
        i += 8
        return int.from_bytes(head[i - 8 : i], "little")

    for _ in range(number()):
        length = number()
        name = head[i : i + length].decode()
        i += length
        length = number()
        part = data[body : body + length]
        body += length
        lines, mark, _ = part.partition(b"\n--@ body ")
        lines = [it for it in lines.decode().split("\n") if not re.match("--@ (seal|head|digest) ", it)]
        need(mark and sum(it.startswith("--@ content sha256:") for it in lines) == 1, "a carried module without its head", name)
        need(name not in modules, "a carried module twice", name)
        says = hashlib.sha256("\n".join([*lines, str(length)]).encode()).hexdigest()
        modules[name] = (says, hashlib.sha256(part).hexdigest())
    need(body == len(data) - 40 and (len(head) - i) % 8 == 0, "an interface of another length")
    return data[: at - 25] + data[at - 8 : at], words, modules


# The typing step of a sliced crate writes only this (compiler/cli/rattle/src/proofs.rt), since each verdict checks the types of
# its own slice. Only the library is sliced. A harness of tests with none to prove leaves an empty theorem.
PASSED = b"passed\n"


def says_little(name, data):
    """Whether it's one of the two files that have no head, and as they have to be"""
    if name.startswith("library/") and name.endswith(".typing"):
        return data == PASSED
    return name.endswith(".tests.theorem") and not data


STAMPED = (".contracts", ".contracts.below", ".contracts.layouts", ".contracts.records", ".theorem", ".typing")
PIECE = re.compile(r"\.piece'[\d_]+$")
# What the steps write that prove no crate: interfaces, the logics, which the walk reads, their hashes, and the copy of the
# compiler, which `build` compares.
OTHER_STEPS = {"RattleInterface": r"\.(rti|rtc)$", "RattleLogic": r"\.logic/", "Action": r"\.hashes$", "Genrule": r"^rattle$"}


def kind(path):
    """How a file is compared: stamped, question, answers, proof, or None for what is no proof file."""
    name = path.rsplit("/", 1)[-1]
    if name.endswith(STAMPED):
        return "stamped"
    if not name.endswith(".oantt") or not re.search(r"\.(contracts|theorem|typing)\.cache/", path):
        return None
    if re.search(r"-crate-needs(-|\.)", name):
        return "proof"
    return "answers" if re.search(r"-crate-answers(-|\.)", name) else "question"


def rows_of(data):
    """item -> what antt's tables say of how it's used: sealed, private, unfoldable, its levels and what is implicit"""
    line = re.search(rb"\n--@ interface ([^\n]*)", data.partition(b"\n--@ body ")[0])
    tables, rows = json.loads(line[1]) if line else {}, {}
    for row in tables.get("globals", ()):
        rows[row["name"]] = [{k: v for k, v in row.items() if k != "span" and v != row["name"]}]
    for row in tables.get("exports", ()):
        name = tables["globals"][row["global"]]["name"]
        rows[name].append({k: v for k, v in row.items() if k != "global" and v != name})
    return rows


def items_of(data, whole=True):
    """For each item of a module its name and all that it says: what is before its terms, these, what is behind them, and how
    it's used"""
    rows, module = rows_of(data), re.search(rb"\n--@ module (\S+)", data)[1].decode()
    for name, item in reaches.Module(data).items().items():
        form = item[4]
        if form[0] in (1, 2):
            first, nodes, last = form[:1], form[1], form[2:]
        elif whole:
            first, nodes, last = form[:2], form[2], form[3:]
        else:
            (first, nodes), last = reaches.statement(item), ()
        yield name, first, nodes, last, rows.get(name[len(module) + 1 :])


def hashed(says, plain):
    """One hash of all that an item says. `plain` gives each name as it's compared."""
    first, nodes, last, rows = says

    def deep(it):
        if isinstance(it, dict):
            return {k: deep(it[k]) for k in sorted(it)}
        return [deep(x) for x in it] if isinstance(it, list) else plain(it) if isinstance(it, str) else it

    if len(last) == 3:
        last = (*last[:2], tuple(map(plain, last[2])))
    said = [(tag, (*map(plain, fields[:2]), *fields[2:]) if tag in reaches.REFERENCES else fields) for tag, fields in nodes]
    return hashlib.sha256(repr((first, said, last, deep(rows))).encode()).hexdigest()


# What the head of a module says of the file and of the check that made it: hashes of the file, and what antt looked at, each with
# a hash of what it found there. What the module itself says is in its other lines, with `content`, the hash of all that a
# reader can see (antt-elab/src/artifact.rs, at the top).
OF_THE_CHECK = ("seal", "head", "digest", "saw", "stands", "reads", "directory")


def told(written, path, changed=(), whole=True):
    """What a module says: the lines of its head, and for each item a hash of its statement and, if `whole`, of its body"""
    folder, data, names_proofs, out = path.rpartition("/")[0], written.read(path), False, {}
    known = {}

    def plain(name):
        nonlocal names_proofs
        if name not in known:
            module = written.proof_of(folder, name) if isinstance(name, str) else None
            names_proofs |= module is not None
            known[name] = name if module is None else written.plain(folder, module, name)
        return known[name]

    def is_proof(module):
        return kind(f"{folder}/{module}.oantt") in ("proof", "answers")

    for name, *says in items_of(data, whole):
        said = hashed(says, plain)
        need(out.setdefault(plain(name), said) == said, "two items of one name", path, name)
    lines = []
    for line in data.partition(b"\n--@ body ")[0].decode().split("\n"):
        _, key, *words = line.split(" ")
        # That hash covers the names of pieces too.
        if key in OF_THE_CHECK or (key == "content" and names_proofs):
            continue
        if key == "import":
            # The hashes on this line are those of the other module's table.
            if is_proof(words[0]):
                line = f"--@ import {PIECE.sub('', words[0])}"
            elif words[0].split(".")[0] in changed:
                line = f"--@ import {words[0]}"
        elif key == "walked":
            # Fours: a module to which names of the text led, and where they stand. For a goal it's the piece that has the goal.
            fours = [words[i : i + 4] for i in range(0, len(words), 4)]
            line = " ".join(["--@ walked", *(" ".join(four) for four in fours if not is_proof(four[0]))])
        elif key == "interface":
            interface = json.loads(" ".join(words))
            for use in interface.get("uses", ()):
                use["of"] = plain(use["of"])
            line = "--@ interface " + json.dumps(interface, sort_keys=True)
        if line not in lines:
            lines.append(line)
    out["the head"] = lines
    return out


def read_apart(written, path, whole):
    """For each item of a module its name, a hash, and the names of proofs in it. It may run in a process of its own, so it
    gives back the names that `written` met here."""
    folder, out, known = path.rpartition("/")[0], [], {}
    before, written.names = written.names, {}
    for name, *says in items_of(written.read(path), whole):
        its = set()

        def plain(it, its=its):
            if it not in known:
                module = written.proof_of(folder, it) if isinstance(it, str) else None
                known[it] = (module, it if module is None else written.plain(folder, module, it))
            if known[it][0]:
                its.add(it)
            return known[it][1]

        said = hashed(says, plain)
        out.append((name, plain(name), said, its))
    met, written.names = written.names, before
    return folder, out, met


def read_run(written, steps, missing):
    """All that is compared of one command, by Bazel's list"""
    made = {k: {} for k in ("stamped", "question", "answers", "goals", "sums", "proof", "other", "unknown")}
    answers, proofs, questions = [], [], []
    for step in steps:
        for name, digest in step["made"].items():
            which = kind(name)
            if which is None:
                made["other" if re.search(OTHER_STEPS.get(step["step"], "(?!)"), name) else "unknown"][name] = step["step"]
            elif which == "stamped":
                data, has_interface = written.read(name), name.endswith((".contracts", ".theorem", ".typing"))
                made[which][name] = digest if says_little(name, data) else taken_apart(data, has_interface)
            elif which == "answers":
                answers.append(name)
            else:
                made[which][name] = digest
                if which == "proof":
                    proofs.append(name)
                elif which == "question":
                    questions.append(name)
    for folder in sorted({name.rpartition("/")[0] for name in proofs}):
        written.find_sums(folder)
        # Every definition, also one that no goal names. A lemma about it is a part of the proofs.
        for name in written.sums[folder]:
            if not name.endswith("-lemma"):
                short = f"{folder} {written.plain(folder, written.proof_of(folder, name), name)}"
                made["sums"][short] = made["sums"].get(short, 0) + 1
    # The statement of an answer mostly only names a goal. That stands in `needs`, and may name more there.
    todo, items = [], {}
    for folder, its, names in spread(lambda name: read_apart(written, name, False), answers):
        written.meet(names)
        for _, short, said, others in its:
            need(made["answers"].setdefault(f"{folder} {short}", said) == said, "two answers of one name", folder, short)
            todo += [(folder, name) for name in others]
    # So does a statement in a proof written by hand, or a theorem's. Such a module can have the same bytes in both runs although
    # the goal that it names says another thing.
    with_proofs = {name.rpartition("/")[0] for name in proofs}
    questions = [name for name in questions if name.rpartition("/")[0] in with_proofs]
    for folder, its, names in spread(lambda name: read_apart(written, name, False), questions):
        written.meet(names)
        todo += [(folder, name) for _, _, _, others in its for name in others]
    for folder, its, names in spread(lambda name: read_apart(written, name, True), proofs):
        written.meet(names)
        items.update(((folder, name), (short, said, others)) for name, short, said, others in its)
    done = set()
    while todo:
        folder, name = it = todo.pop()
        if it in done:
            continue
        done.add(it)
        # A sealed definition has its body in an item beside it.
        for its in (it, (folder, name + ".@unfolding")):
            if its in items:
                short, said, others = items[its]
                need(made["goals"].setdefault(f"{folder} {short}", said) == said, "two goals of one name", folder, short)
                todo += [(folder, other) for other in others]
    return made, dict(Counter(f"{step['step']} {step['label']}" for step in steps)), missing


def unlike(one, two):
    """The items that two modules don't have alike, or the lines of their heads"""
    odd = [it for it in sorted(one.keys() | two.keys()) if one.get(it) != two.get(it)]
    return odd if odd != ["the head"] else sorted(set(one["the head"]) ^ set(two["the head"])) or odd


def stamps(name, one, two, changed, carried):
    """What two stamped files don't have alike, though they have to. `carried` gets the modules with other hashes."""
    bad = [] if one["rest"] == two["rest"] else [["differs after its head, or in it", name]]
    if one["axioms"] != two["axioms"]:
        bad.append(["other axioms", name, one["axioms"], two["axioms"]])
    libraries, later = one["libraries"], two["libraries"]
    odd = {k for k in libraries.keys() | later.keys() if libraries.get(k) != later.get(k)}
    if odd - changed:
        bad.append(["the hash of a library that didn't change", name, sorted(odd - changed)])
    if (changed & libraries.keys()) - odd:
        bad.append(["the same hash for a library that changed", name, sorted((changed & libraries.keys()) - odd)])
    x, y = one["carried"], two["carried"]
    if list(x) != list(y):
        bad.append(["carries other modules", name, *sorted(x.keys() ^ y.keys())[:5]])
    bad += [["a carried module says another thing", name, it] for it in x.keys() & y.keys() if x[it][0] != y[it][0]]
    if hashes := [it for it in x if it in y and x[it][1] != y[it][1]]:
        carried[name] = hashes
    return bad


def compared(a, b, changed, labels, read, so_far=lambda which, bad: None):
    """What differs that may not, and what was compared. `changed` has the libraries that the commits change, and `read(name,
    whole)` gives what the two modules of that name say. `so_far` is told after each family."""
    bad, allowed = [], {"modules": [], "proofs by hand with another body": [], "carried modules with other hashes": {}}
    (one, steps, missing), (two, others, lacking) = a, b
    if steps != others:
        bad.append(["other steps", sorted(steps.items() ^ others.items())[:20]])
    if missing != lacking:
        bad.append(["other outputs are missing", sorted(set(missing) ^ set(lacking))[:20]])
    # A program without tests of its own has an empty folder for them. Every other step of a proof has to have written something.
    bad += [
        ["a step wrote nothing", name]
        for name in missing
        if re.search(r"\.(contracts|theorem|typing)(\.|$)", name) and ".tests." not in name
    ]
    for label in labels:
        # A program's theorem checks its contracts too, so it has no step for them.
        for step in ("RattleTheorem",) if label in PROGRAMS else ("RattleContracts", "RattleTheorem", "RattleTyping"):
            if f"{step} {label}" not in steps:
                bad.append(["no such step", step, label])
    for which in ("sums", "answers", "goals", "stamped", "question"):
        x, y = one[which], two[which]
        # Only the large crates have sums with a name.
        if not x and which != "sums":
            bad.append(["nothing to compare", which])
        bad += [["only in one run", which, n] for n in sorted(x.keys() ^ y.keys())]
        for n in sorted(x.keys() & y.keys()):
            if isinstance(x[n], dict) and isinstance(y[n], dict):
                bad += stamps(n, x[n], y[n], set(changed), allowed["carried modules with other hashes"])
            elif x[n] != y[n] and which != "question":
                bad.append(["differs", which, n])
            elif x[n] != y[n]:
                odd = unlike(*read(n, True))
                by_hand = re.search(r"-crate-proofs[.][^/]*$", n)
                if odd and by_hand and not unlike(*read(n, False)):
                    allowed["proofs by hand with another body"].append(n)
                elif odd:
                    bad.append(["differs", which, n, *odd[:3]])
                else:
                    allowed["modules"].append(n)
        so_far(which, bad)
    unknown = sorted((one["unknown"] | two["unknown"]).items())
    bad += [
        ["a step of the compiler wrote a file of no known kind", step, name] for name, step in unknown if step.startswith("Rattle")
    ]
    made_by = [{v["compiler"] for v in run["stamped"].values() if isinstance(v, dict)} for run in (one, two)]
    bad += [["stamped by more than one compiler", sorted(names)] for names in made_by if len(names) != 1]
    if made_by[0] & made_by[1]:
        bad.append(["one compiler wrote both", sorted(made_by[0] & made_by[1])])
    counts = {which: len(one[which]) for which in one}
    counts["proofs that differ"] = sum(
        one["proof"].get(n) != two["proof"].get(n) for n in one["proof"].keys() | two["proof"].keys()
    )
    counts["unknown"] = [f"{step} {name}" for name, step in unknown]
    counts["differ as they may"] = allowed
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
            ends = (
                "dangling" in fields
                and nodes[fields["dangling"]][0] == 12
                and not str(nodes[fields["dangling"]][1][1]).endswith("[]")
            )
            what = (
                "io"
                if "io_described" in fields
                else "locks"
                if "changing_described" in fields
                else "future"
                if "lasts" in fields
                else "ended lifetimes"
                if ends
                else "plain"
            )
            empty = nodes[at][0] == 8 or (nodes[at][0] == 9 and not nodes[at][1])
            found[what, "new" if new else "no callees" if empty else "old"] += 1
    return found, depth


# ---- What a run with a fault says


def failures(text):
    """(step, label) -> what it said, for each step that Bazel calls failed: all up to Bazel's next line"""
    parts = re.split(r"(?m)^(?=(?:ERROR|WARNING|INFO|DEBUG|Target|FAILED): ?|Target //)", text)
    found = {}
    for part in parts:
        if m := re.match(r"ERROR: .*?: Checking the (\w+) of (//\S+) failed: ", part):
            need((m[1], m[2]) not in found, "a step failed twice", m[2])
            found[m[1], m[2]] = part
    return found


def refusals(text):
    """label -> [function, antt's reason] of each generated proof that antt refused in its theorem, and the steps that failed
    without that"""
    refused, bad = {}, []
    for (step, label), said in sorted(failures(text).items()):
        if step == "theorem" and (found := REFUSED.findall(said)):
            refused[label] = [[name, reason[:200]] for name, reason in found]
        else:
            bad.append(["a step failed, but antt refused no generated proof in it", step, label, said[-300:]])
    return refused, bad


# ---- The runs


class Runs:
    def __init__(self, pair, out):
        self.pair, self.out, self.written, self.steps = pair, out, {}, {"A": [], "B": []}
        self.deadline = time.monotonic() + LIMIT

    def root(self, arm):
        root = (self.pair / arm / "rattle/bazel-bin").resolve(strict=True)
        need(root.is_relative_to((self.pair / ("base-" + arm)).resolve()), "wrong output folder")
        return root

    def build(self, tag, arm, labels, log=False, group="own_proofs", may_fail=False):
        folder = self.out / tag
        folder.mkdir()
        spawns = self.pair / f"{tag}.spawns.json"
        command = [
            "/usr/bin/time",
            "-o",
            str(folder / "build.time"),
            "-f",
            "%e,%U,%S,%M,%x",
            "bazelisk",
            "--ignore_all_rc_files",
            "--batch",
            f"--output_base={self.pair / ('base-' + arm)}",
            "build",
            *COMMON,
            f"--profile={folder / 'profile.gz'}",
            f"--output_groups={group}",
        ]
        if log:
            command.append(f"--execution_log_json_file={spawns}")
        left = self.deadline - time.monotonic()
        need(left > 60, "the time is over", tag)
        print(time.strftime("%H:%M:%S"), tag, *labels, flush=True)
        with (folder / "bazel.log").open("xb") as stream:
            code = subprocess.run(
                [*command, *labels], cwd=self.pair / arm / "rattle", stdout=stream, stderr=subprocess.STDOUT, timeout=left
            ).returncode
        if code:
            print(
                "\n".join(
                    s[:300] for s in (folder / "bazel.log").read_text(errors="replace").splitlines() if not s.startswith("proof-")
                )[-4000:],
                flush=True,
            )
        need(code == 0 or (may_fail and code == 1), "exit", code, tag)
        need(
            digest_of(self.root(arm) / "rattle") == digest_of(self.pair / arm / "rattle/build/rattle"),
            "Bazel used another compiler",
            tag,
        )
        return spawns

    def listing(self, tag, arm, labels, group):
        """One command and its list, which is kept before anything is made of it"""
        log = self.build(tag, arm, labels, log=True, group=group)
        steps = listed(log)
        pack(self.out / f"{tag}.listed.json.gz", steps)
        log.unlink()
        self.steps[arm] += steps
        return steps

    def reading(self, tag, arm, labels, steps):
        """Returns what this command's files lack by themselves, and what is compared."""
        written = self.written.setdefault(arm, Written(self.root(arm)))
        missing = written.add(steps)
        made = read_run(written, steps, missing)
        # With these of both compilers the comparison can be made again, but for the questions with other bytes.
        pack(self.out / f"{tag}.heads.json.gz", made[0]["stamped"])
        pack(self.out / f"{tag}.said.json.gz", {which: made[0][which] for which in ("question", "answers", "goals", "sums")})
        print(time.strftime("%H:%M:%S"), tag, "read", {which: len(it) for which, it in made[0].items()}, flush=True)
        return [[tag, *it] for it in incomplete(written, steps, labels)], made

    def each(self, *parts):
        """Runs each part. One that stops is named, and the others still say what they find."""
        bad, result = [], {}
        self.bad, self.result = bad, result
        for name, part in parts:
            try:
                bad += [[name, *it] for it in part(result)]
            except Exception as error:
                traceback.print_exc()
                bad.append([name, "stopped", repr(error)[:500]])
            write(self.out / "result.json", dict(result, problems=bad))
        print(json.dumps(dict(result, problems=bad), indent=1, ensure_ascii=False)[:20000])
        return not bad

    def files(self, work):
        name, self.labels, group = ("small", SMALL, "crate_theorem") if work == "small" else (work, WIDE[work], "own_proofs")
        steps = {}

        def make(_):
            steps.update({arm: self.listing(name + arm, arm, self.labels, group) for arm in "AB"})
            return []

        # What was made is kept first, since the time may end while it's compared.
        parts = [("made", make), ("kept files", self.keep), (name, lambda result: self.both(result, name, self.labels, steps))]
        return self.each(*parts, *[("certificates", self.kinds)] * (work == "small"))

    def both(self, result, name, labels, steps):
        """Compares what the two compilers write for these crates"""
        (bad, a), (more, b) = (self.reading(name + arm, arm, labels, steps[arm]) for arm in "AB")
        changed = json.loads((self.out / "libraries.json").read_text())

        def read(path, whole):
            return [told(self.written[arm], path, changed, whole) for arm in "AB"]

        def so_far(which, found):
            """Kept at once, since the time may end before the rest"""
            print(time.strftime("%H:%M:%S"), name, which, "compared,", len(found), "differences so far", flush=True)
            bad_now = [*self.bad, [name, "not compared to the end, only up to", which], *([name, *it] for it in found)]
            write(self.out / "result.json", dict(self.result, problems=bad_now))

        found, result[name] = compared(a, b, changed, labels, read, so_far)
        found += bad + more
        print(name, result[name], len(found), "differences that may not be", found[:10], flush=True)
        return found

    def keep(self, result):
        """modules.zip: every listed module but the large crates' proofs, once, by its digest, and for each compiler which
        folder had which. walk.py reads it, and the comparison can be made again from it and needs.zip, which has those proofs.
        It goes by the lists alone, so it keeps what there is after a comparison that stopped, too."""
        small = [label for label in self.labels if label in SMALL]
        bad = self.kept("modules.zip", result, lambda path, label: kind(path) != "proof" or label in small)
        if len(small) < len(self.labels):
            bad += self.kept("needs.zip", result, lambda path, label: kind(path) == "proof" and label not in small)
        return bad

    def kept(self, zipped, result, is_kept):
        bad, seen = [], set()
        index = {"labels": self.labels, "A": {}, "B": {}}
        with zipfile.ZipFile(self.out / zipped, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
            for arm, steps in self.steps.items():
                for step in steps:
                    for name, digest in step["made"].items():
                        folder, _, file = name.rpartition("/")
                        if not file.endswith(".oantt") or (kind(name) is None and not folder.endswith(".logic")):
                            continue
                        if not is_kept(name, step["label"]):
                            continue
                        if digest not in seen:
                            place = self.root(arm) / name
                            if not place.is_file() or digest_of(place) != digest:
                                bad.append(["not the listed file", arm, name])
                                continue
                            out.write(place, digest)
                            seen.add(digest)
                        its = index[arm].setdefault(folder, dict(logic=step["logic"], modules={}))
                        its["modules"][file[:-6]] = digest
            out.writestr("index.json", json.dumps(index, sort_keys=True))
        result[f"files in {zipped}"] = len(seen)
        return bad

    def kinds(self, result):
        """Reads the certificates in B's proofs. Later parts go by what is found here."""
        bad, self.certificates, self.deep = [], {}, {}
        for label in SMALL:
            count, depth, folder = Counter(), set(), label[2:].replace(":", "/") + ".theorem.cache"
            for module in self.written["B"].folders[folder]["modules"]:
                if kind(f"{folder}/{module}.oantt") == "proof":
                    c, d = forms(self.written["B"].read(f"{folder}/{module}.oantt"))
                    count += c
                    depth |= d
            self.certificates[label], self.deep[label] = count, len(depth)
            if label in KINDS and not count[KINDS[label]]:
                bad.append(["no certificate of this kind in this form", label, *KINDS[label]])
            wrong = [k for k in count if k[1] == ("new" if k[0] in ("locks", "future") else "old")]
            if wrong:
                bad.append(["a certificate in the other form", label, [" ".join(k) for k in wrong]])
        result["certificates"] = {
            label: {" ".join(k): n for k, n in sorted(count.items())} for label, count in self.certificates.items()
        }
        result["functions that look up the depth"] = self.deep
        print(json.dumps(result["certificates"], indent=1), self.deep, flush=True)
        return bad

    def touched(self, name):
        """The crates in which this fault changes a certificate"""
        if name not in TOUCHES:
            return sorted((label for label in SMALL if self.deep[label]), key=lambda label: -self.deep[label])[:3]
        what, form = TOUCHES[name]
        return [
            label
            for label in FAULTS[name]
            if any(n and k[1] == form and what in (None, k[0]) for k, n in self.certificates[label].items())
        ]

    def planted(self):
        def before(_):
            steps = self.listing("before", "B", SMALL, "crate_theorem")
            bad, self.before = self.reading("before", "B", SMALL, steps)
            return bad

        return self.each(("before", before), ("certificates", self.kinds), ("faults", self.faults))

    def faults(self, result):
        """Each faulty compiler stands in for B's for a while. Everything that it writes is made anew, since Bazel sees another
        compiler."""
        bad, table, seen = [], result.setdefault("faults", {}), {}
        place = self.pair / "B/rattle/build/rattle"
        right = self.pair / "right"
        shutil.copy2(place, right)
        seen[digest_of(right)] = "the right compiler"
        try:
            for name in FAULTS:
                labels, faulty = self.touched(name), self.pair / ("fault-" + name)
                if not faulty.exists():
                    bad.append(["the faulty compiler doesn't build", name])
                    continue
                other = seen.setdefault(digest_of(faulty), name)
                if other != name or not labels:
                    bad.append(["no fault of its own", name, other] if labels else ["no crate that this fault touches", name])
                    continue
                shutil.copy2(faulty, place)
                self.build("fault-" + name, "B", labels, group="crate_theorem", may_fail=True)
                refused, wrong = refusals((self.out / ("fault-" + name) / "bazel.log").read_text(errors="replace"))
                table[name] = {
                    "crates that it touches": labels,
                    "proofs that antt refused": {label: [len(it), *it[:2]] for label, it in refused.items()},
                }
                print(name, table[name], flush=True)
                bad += [[name, *it] for it in wrong] + (
                    []
                    if refused.keys() & set(labels)
                    else [["a planted fault that antt doesn't refuse in a crate that it touches", name]]
                )
        finally:
            shutil.copy2(right, place)
        # With the right compiler each of these crates is proved again, and every file is what it was before.
        labels = sorted({label for it in table.values() for label in it["crates that it touches"]})
        del self.written["B"]
        more, (made, steps, _) = self.reading("after", "B", labels, self.listing("after", "B", labels, "crate_theorem"))
        bad += more + [["not proved again", label] for label in labels if f"RattleTheorem {label}" not in steps]
        return bad + [
            ["another file than before the faults", which, name]
            for which in ("stamped", "question", "answers", "goals", "proof")
            for name, it in made[which].items()
            if self.before[0][which].get(name) != it
        ]


def main():
    pair, work = Path(sys.argv[1]).resolve(), sys.argv[2]
    need(
        os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled",
        "disposable runner of this repository only",
    )
    runs = Runs(pair, Path("times").resolve())
    return 0 if (runs.planted() if work == "faults" else runs.files(work)) else 1


if __name__ == "__main__":
    sys.exit(main())
