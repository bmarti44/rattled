# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two fresh builds by one compiler, A with the old checker and C with the new one. Every file that the steps of the proofs
wrote is compared, byte by byte. Four things in them have to differ, since they say which logic the step had, and only where
that is so may two files differ:

- The head of a stamped file has the hash of the checker's sources.
- antt's records (antt-facade/src/records.rs) say which interface each check read and wrote, by its hash.
- An interface carries parts of modules. Each item there has a hash of all that it rests on, `Rests::whole`
  (antt-formats/src/parts.rs), and a theorem rests on the checker. Its statement has a hash of its own, which has to be the same.
  The seal, the index and the checksums follow from these, and are held to be right.
- A checked module says what its check read, in the lines `seal`, `head`, `digest`, `reads`, `saw` and `stands` and at its end.
  Its items, its interface and the hashes that it shows have to be the same bytes.

The hashes of records and parts have to differ in step: one hash of A always stands for the same one of C, and the other way
round, and each that a check read is one that another wrote.

No difference stops the comparison of the others. Every pair of files with other bytes goes into differs.tar.zst, whether it
may differ or not, and what was found about each into compared.json.gz."""

import gzip
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import traceback
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import formats
import reaches
import same
from steps import LABELS, commands, need

PROOF = re.compile(r"-crate-(needs|answers|proofs)(-|\.)")
STAMPED = (".contracts", ".contracts.below", ".contracts.layouts", ".contracts.records", ".theorem", ".typing")
WITH_INTERFACE = (".contracts", ".theorem", ".typing")
STEPS = ("RattleTheorem", "RattleContracts", "RattleTyping")
# What of a module's head is about the check.
OF_THE_CHECK = ("seal", "head", "digest", "reads", "saw", "stands")
HEAD = re.compile(rb"rattle ([0-9a-f]{16}) ([a-z-]+)\n")
RECORD = re.compile(
    rb'\{"checked":\[[^\]]*\],"lines":\{[^}]*\},"read":\[(?:"[0-9a-f]{64}",?)*\],"root":"[^"]*","wrote":"[0-9a-f]{64}"\}\n'
)
FOLDERS = "the folders sha256:"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checker_hash(folder):
    # Same framing and lexical order as bazel/hash_library.sh.
    files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.antt"))
    need("Tests.antt" in files and "Proofs/Tests.antt" in files, "no checker")
    data = b"".join((folder / f).read_bytes() + b"\0" for f in files)
    return digest(len(data).to_bytes(8, "little") + data).encode()


def outputs(log):
    files, actions = {}, Counter()
    for event in commands(log):
        mnemonic, target = event.get("mnemonic"), event.get("targetLabel")
        if mnemonic not in STEPS:
            continue
        actions[mnemonic, target] += 1
        for f in event.get("actualOutputs", []):
            key = f["path"].split("/bin/", 1)[-1]
            need(key not in files, "duplicate", key)
            files[key] = f["digest"]["hash"]
    for label in LABELS:
        stem = label[2:].replace(":", "/")
        for phase in ("Theorem", "Contracts", "Typing"):
            name = f"{stem}.{phase.lower()}"
            need(actions["Rattle" + phase, label] == 1 and name in files, "missing action", name)
        owned = [p for p in files if p.startswith(stem + ".theorem.cache/")]
        for kind in ("-crate-goals", "-crate-needs", "-crate-answers"):
            need(any(kind in p for p in owned), "missing family", stem, kind)
    return files, actions


def unpack(p, data):
    k = data.split(b"\n--@ kernel ", 1)[1].split(b"\n", 1)[0].decode()
    bad = []
    h, interface, items, shown, _ = same.checked(str(p), data, k, p.name[:-6], bad)
    need(not bad, "bad seal or checksum", p, bad[:3])
    return h, interface, items, shown


def compare_parts(a, b, key):
    # Includes every private item, whole statements and proof bodies, names, levels and rests-on.
    need(a[1:] == b[1:], "interface, kernel items or displayed hashes changed", key)
    stable = [{k: v for k, v in x[0].items() if k not in OF_THE_CHECK} for x in (a, b)]
    odd = sorted(k for k in stable[0].keys() | stable[1].keys() if stable[0].get(k) != stable[1].get(k))
    need(not odd, "other header change", key, odd)


def check_observed(a, b, roots):
    # Validate changed observations in the same build. Reads themselves are allowed to differ.
    for root, one, other in ((roots[0], a, b), (roots[1], b, a)):
        for line in set(one["saw"]) - set(other["saw"]):
            m, public, private = line.split()
            location = "compiler/front_logic.logic"
            if not (root / location / (m + ".oantt")).is_file():
                location = "bazel/checked_logic.logic"
            path = root / location / (m + ".oantt")
            owner = unpack(path, path.read_bytes())[0]
            exports = owner["exports"][0].split()
            need(
                owner["kernel"] == one["kernel"] and all(x == "-" or x == exports[i] for i, x in enumerate((public, private))),
                "wrong observation",
                m,
            )


class Stamped:
    """A file that the compiler stamped with its logic, in its parts"""

    def __init__(self, data, has_interface):
        m = HEAD.match(data)
        need(m, "unknown compiler stamp")
        i = m.end()
        start = i + 8 + int.from_bytes(data[i : i + 8], "little")
        end = data.index(b"\0", start)
        found = re.findall(rb"(?m)^RattleChecker ([0-9a-f]{64}) ", data[start:end])
        need(len(found) <= 1, "the checker twice", found)
        self.checker = found[0] if found else None
        # With the compiler, the list of files and the axioms
        self.head = data[:start] + data[start:end].replace(self.checker or b"\0", b"<checked>")
        value, self.words, self.carried = carried(data[end:]) if has_interface else (data[end:], b"", {})
        need(len(value) > 8, "no value")
        # Its last eight bytes are its checksum.
        self.value, self.sum = value[:-8], value[-8:]
        self.records = [json.loads(line) for line in RECORD.findall(self.value)]
        self.rest = RECORD.sub(b"<record>", self.value)
        need(b'{"checked"' not in self.rest, "a record of another form")


def carried(data):
    """The interface at the end, as `encode_interface` in antt-facade/src/interface.rs writes it. Returns what is before it
    without the checksum that ties the two, the interface's first words, and the bytes of each module in it."""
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
        need(name not in modules, "a carried module twice", name)
        modules[name] = data[body : body + length]
        body += length
    need(body == len(data) - 40 and (len(head) - i) % 8 == 0, "an interface of another length")
    return data[: at - 25] + data[at - 8 : at], words, modules


class Notes:
    """The hashes in the records and parts of all files of both builds. What one file says of another is judged at the end."""

    def __init__(self):
        self.pairs, self.back, self.wrote, self.reads = {}, {}, set(), []

    def pair(self, key, x, y):
        need(self.pairs.setdefault(x, y) == y and self.back.setdefault(y, x) == x, "one hash stands for two", key, x, y)

    def add(self, key, one, two):
        """Two records at the same place: all but the hashes has to be the same."""
        plain = [{**it, "read": len(it["read"]), "wrote": "", "root": re.sub("[0-9a-f]{64}$", "", it["root"])} for it in (one, two)]
        need(plain[0] == plain[1], "a record says another thing", key, [k for k in plain[0] if plain[0][k] != plain[1][k]])
        self.pair(key, one["wrote"], two["wrote"])
        if one["root"].startswith(FOLDERS):
            self.pair(key, one["root"], two["root"])
        self.wrote.add(one["wrote"])
        self.reads.append((key, one["read"], two["read"]))

    def faults(self):
        for key, one, two in self.reads:
            unknown = sorted(set(one) - self.wrote)
            if unknown:
                yield key, f"read what no check here wrote: {unknown[:3]}"
            elif sorted(self.pairs[it] for it in one) != sorted(two):
                yield key, "a check read another interface"


class Part:
    """The clusters of a carried part and the index behind them, as antt-formats/src/parts.rs and parts/index.rs write them.
    `plain` is every byte but the hashes of all that an item rests on, which are in `whole`, and the index's checksums, which
    have to be right."""

    def __init__(self, data, index):
        self.data, self.at, self.plain, self.whole = data, 4, bytearray(data), []
        need(data[:4] == b"APT3", "no part")
        clusters = [self.cluster() for _ in range(self.number())]
        need(self.at == len(data), "a part of another length")
        sizes = [int.from_bytes(index[i : i + 4], "little") for i in range(12, 48, 4)]
        need(index[:4] == b"APX1" and len(index) == 48 + sum(sizes) + 8, "no index")
        need(index[-8:] == formats.xx(index[:-8]).to_bytes(8, "little"), "an index with a wrong checksum")
        self.data, self.at, self.index = index, 48, bytearray(index)
        self.index[-8:] = bytes(8)
        for its in clusters:
            at = self.at
            sums = formats.xx(its).to_bytes(8, "little"), hashlib.sha256(its).digest()[:16]
            need((index[at + 8 : at + 16], index[at + 32 : at + 48]) == sums, "a cluster with a wrong checksum")
            self.index[at + 8 : at + 16], self.index[at + 32 : at + 48] = bytes(8), bytes(16)
            self.at += 48
        # The names, and the items of other modules, each with what it rests on. The widths are those of `WIDTHS`.
        names, listed = 48 + sizes[0], 48 + sum(sizes[:3])
        for start, size, width, before in ((names, sizes[1], 44, 12), (listed, sizes[3], 40, 8)):
            for self.at in range(start + before, start + size, width):
                self.hash(self.index)

    def number(self):
        n = shift = 0
        while True:
            byte = self.data[self.at]
            self.at += 1
            n |= (byte & 127) << shift
            if byte < 128:
                return n
            shift += 7

    def string(self):
        size = self.number()
        self.at += size

    def hash(self, plain):
        self.whole.append(self.data[self.at : self.at + 32].hex())
        plain[self.at : self.at + 32] = bytes(32)
        self.at += 32

    def cluster(self):
        start = self.at
        self.string()  # its key
        if self.number() & 4:
            self.at += 32
        self.string()  # the clusters that it needs
        size = self.number()
        end = self.at + size
        for _ in range(self.number()):
            self.string()
            self.hash(self.plain)
            more = self.number()
            need(more <= 2, "more hashes of an item than antt writes", more)
            if more:
                self.at += 32  # of its statement, and of the axioms that it rests on
            if more == 2:
                self.hash(self.plain)
        for _ in range(self.number()):
            self.string()
            for _ in range(self.number()):
                self.string()
                self.hash(self.plain)
        need(self.at <= end, "a list of another length")
        self.at = end  # behind the hashes of a record's rows
        self.string()  # its items
        self.string()  # their rows
        need(self.at <= len(self.data), "a part that ends too soon")
        return self.data[start : self.at]


def compare_stamped(a, b, key, hashes, notes):
    """Returns what differs, as it may"""
    if a in (b"", b"passed\n"):
        # A sliced crate's typing step, as for the whole library, says only that it passed.
        need(a == b, "passed in one build only", key)
        return []
    one, two = [Stamped(it, key.endswith(WITH_INTERFACE)) for it in (a, b)]
    need((one.checker is None) == (two.checker is None), "the checker in one build only", key)
    if one.checker:
        need([one.checker, two.checker] == hashes, "wrong checker hash", key)
    need(one.head == two.head, "other compiler, files or axioms", key)
    need(one.rest == two.rest and one.words == two.words, "other stamped bytes differ", key)
    need(len(one.records) == len(two.records), "other records", key)
    for its in zip(one.records, two.records):
        notes.add(key, *its)
    need(one.value != two.value or one.sum == two.sum, "other checksum of the same value", key)
    need(list(one.carried) == list(two.carried), "carries other modules", key)
    found = ["records"] if one.records != two.records else []
    for name in one.carried:
        x, y = one.carried[name], two.carried[name]
        if x != y:
            compare_carried(x, y, f"{key} {name}", notes)
            found.append("what carried items rest on")
    return sorted(set(found))


def compare_carried(a, b, key, notes):
    parts = []
    for data in (a, b):
        head, mark, body = data.partition(b"\n--@ body ")
        lines = head.decode().split("\n")
        words = dict(line.removeprefix("--@ ").partition(" ")[::2] for line in lines)
        need(
            mark and "part" in words and words["shows"] == "6" and words["reads"] == "complete 0 6",
            "no part that reads nothing",
            key,
        )
        # The file's own three hashes. They are of all its bytes.
        formats.artifact(data, words["kernel"].encode())
        lines = [line for line in lines if line.split(" ")[1] not in ("seal", "head", "digest")]
        body = body.partition(b"\n")[2]
        index = len(body) - 12 - int(words["directory"])
        parts.append((lines, body[-12:], Part(body[:index], body[index:-12])))
    (lines, rest, one), (others, its, two) = parts
    need(lines == others and rest == its, "a carried part's head", key, sorted(set(lines) ^ set(others))[:4])
    need(one.plain == two.plain and one.index == two.index, "a carried part's items", key)
    for x, y in zip(one.whole, two.whole):
        notes.pair(key, x, y)


def signatures(roots):
    # The two edited modules and the end of the soundness proof.
    for mod, names in {
        "Tests": ("passes", "refusal", "Passes"),
        "Proofs.Tests": ("not_refused", "passed"),
        "Proofs.Function": ("by_checker",),
    }.items():
        base = "RattleChecker." + mod
        paths = [r / "bazel/checked_logic.logic" / (base + ".oantt") for r in roots]
        modules = [reaches.Module(p.read_bytes()).items() for p in paths]
        for name in names:
            key = base + "." + name
            types = [(x[key][0], reaches.statement(x[key]), x[key][4][-1]) for x in modules]
            need(types[0] == types[1], "changed checker theorem", key)
            print(key, digest(repr(types[0]).encode()))


class Found:
    """What is wrong, each with what it's about"""

    def __init__(self):
        self.bad = []

    def add(self, key, *why):
        print("DIFFERS:", key, *why, flush=True)
        self.bad.append([key, *map(str, why)])

    def check(self, key, work, *words):
        try:
            return work(*words)
        except ValueError as error:
            self.add(key, *error.args)
        except Exception as error:  # a file of no known form, say
            traceback.print_exc()
            self.add(key, "couldn't be compared", repr(error))


def compare_file(key, roots, x, y, hashes, notes):
    """Returns the kind of the file and what differs as it may, or nothing if no byte does"""
    paths = [r / key for r in roots]
    a, b = [p.read_bytes() for p in paths]
    need(digest(a) == x[key] and digest(b) == y[key], "changed since Bazel", key)
    if key.endswith(STAMPED):
        return ["stamped", *compare_stamped(a, b, key, hashes, notes)]
    if a == b:
        return None
    need(key.endswith(".oantt"), "a file that says nothing of the logic differs", key)
    left, right = unpack(paths[0], a), unpack(paths[1], b)
    compare_parts(left, right, key)
    check_observed(left[0], right[0], roots)
    # No question may rest on the checker that answers it.
    need(".theorem.cache/" in key and PROOF.search(paths[0].name), "a question's check read another thing", key)
    return ["proofs that read another thing"]


def keep(out, roots, names):
    """Both files of each pair, one after the other. The largest has 0.9 GB, and with a window of 2 GB the second one of a pair
    takes hardly any room. To read it: zstd -dc --long=31 differs.tar.zst | tar -xf -"""
    with (out / "differs.tar.zst").open("xb") as file:
        press = subprocess.Popen(["zstd", "-q", "-T4", "-3", "--long=31"], stdin=subprocess.PIPE, stdout=file)
        with tarfile.open(fileobj=press.stdin, mode="w|") as tar:
            for name in names:
                for arm, root in zip("AC", roots):
                    if (root / name).is_file():
                        tar.add(root / name, f"{arm}/{name}")
        press.stdin.close()
        need(press.wait() == 0, "zstd failed")
    print("Kept", len(names), "pairs,", (out / "differs.tar.zst").stat().st_size, "bytes")


def compare_all(roots, x, y, hashes):
    """Each file that both builds wrote. Returns what is wrong, and for each file that differs as it may, in what"""
    found, notes, kinds, same_bytes = Found(), Notes(), {}, 0
    for key in sorted(x.keys() ^ y.keys()):
        found.add(key, "only in", "A" if key in x else "C")
    for key in sorted(x.keys() & y.keys()):
        kind = found.check(key, compare_file, key, roots, x, y, hashes, notes)
        if kind:
            kinds[key] = kind
        same_bytes += x[key] == y[key]
    for key, why in notes.faults():
        found.add(key, why)
    if not notes.pairs or not same_bytes or not kinds:
        found.add("all", "empty comparison")
    stats = Counter(" and ".join(kind) for kind in kinds.values())
    stats["the same bytes"] = same_bytes
    stats["hashes that were paired"] = len(notes.pairs)
    stats["of these the same in A and C"] = sum(a == b for a, b in notes.pairs.items())
    return found, kinds, stats


def compare(pair, out, pairs):
    trees = [pair / a / "rattle" for a in "AC"]
    roots = [(t / "bazel-bin").resolve(strict=True) for t in trees]
    hashes = [checker_hash(t / "logic/checker/src") for t in trees]
    need(hashes[0] != hashes[1], "same checker")
    (x, ax), (y, ay) = [outputs(pair / f"{arm}.spawns") for arm in "AC"]
    found, kinds, stats = compare_all(roots, x, y, hashes)
    for step in sorted(ax.keys() | ay.keys()):
        if ax[step] != ay[step]:
            found.add(" ".join(step), "another number of steps", ax[step], ay[step])
    found.check("the checker", signatures, roots)
    print("Compared", len(x.keys() & y.keys()), "files:", *(f"{n} {what}" for what, n in stats.items()), sep="\n  ")
    told = dict(bad=found.bad, stats=stats, kinds=kinds, A=x, C=y)
    (out / "compared.json.gz").write_bytes(gzip.compress(json.dumps(told, sort_keys=True).encode()))
    keep(pairs, roots, sorted({key for key in x.keys() | y.keys() if x.get(key) != y.get(key)}))
    if found.bad:
        print(f"error: {len(found.bad)} differences that may not be. The first:", *found.bad[:20], sep="\n  ")
    return not found.bad


if __name__ == "__main__":
    sys.exit(0 if compare(*map(Path, sys.argv[1:])) else 1)
