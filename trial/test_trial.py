# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What the comparison, the gathering of the kernels' inputs and the counting accept and refuse. It runs before anything is
built."""

import contextlib
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import formats
import kernels
import steps

OLD, NEW = b"a" * 64, b"b" * 64
SLICE = "Rattle-alloc-contracts-'-'"


def hashed(text):
    return hashlib.sha256(text.encode()).hexdigest()


def module(name, imports=(), saw=(), body=b"items", read=(), more=()):
    """A checked module of AnTT, with its checksums. Its items aren't real ones. `read`: the names that its check looked up."""
    shown = b"shown"
    content = formats.framed_digest(b"antt-content-2", b"sha256:2", shown).hex()
    lines = [b"--@ antt-checked 98\n", b"", b"--@ kernel k\n", f"--@ module {name}\n".encode()]
    lines += [f"--@ import {it} 0 0\n".encode() for it in imports] + [f"--@ saw {it} - -\n".encode() for it in saw]
    lines += [b"--@ exports sha256:1 sha256:2\n", f"--@ content sha256:{content}\n".encode(), *more]
    reads = b"ARD2" + bytes([len(read)]) + b"".join(bytes([len(it)]) + it.encode() for it in read) + bytes([len(read)])
    reads += b"".join(b"\2" + bytes([at]) + b"h" * 32 + b"\0" for at in range(len(read)))
    lines += [f"--@ shows {len(shown)}\n".encode(), f"--@ reads complete {len(read)} {len(reads)}\n".encode()]
    return sealed(lines, body, shown, reads)


def sealed(lines, body, shown, reads):
    """A checked file with these lines, of which the second is its seal"""
    interface, whole = b"--@ interface x\n", body + shown + reads
    seal = hashlib.sha256()
    for piece in [lines[0], *lines[2:], interface, whole]:
        formats.framed(seal, piece)
    lines[1] = f"--@ seal {seal.hexdigest()}\n".encode()
    head, size = b"".join(lines), f"--@ body {len(whole)}\n".encode()
    head += b"--@ head xxh64:" + formats.digits(formats.xx(head)) + b"\n" + interface
    checked = formats.digits(formats.xx(head + size + body + reads))
    return head + b"--@ digest xxh64:" + checked + b"\n" + size + whole


def part(name, rests, below="1", stated="type", items="items", rows="rows", head=(), named=None, summed=None):
    """What an interface carries of a module: one cluster with two items, of which the second has no hash for its statement, and
    the index. `named`: what the index says that the theorem rests on. `summed`: the bytes that its checksum is of."""

    def text(it):
        it = it if isinstance(it, bytes) else it.encode()
        return bytes([len(it)]) + it

    def sha(it):
        return bytes.fromhex(hashed(it))

    def words(*given):
        return b"".join(it.to_bytes(4, "little") for it in given)

    lists = b"\2" + text("theorem") + sha(rests) + b"\1" + sha(stated) + text("data") + sha(below) + b"\0"
    lists += b"\1" + text("m-crate-needs") + b"\1" + text(".lemma") + sha(below) + sha("a record's row")
    size = len(lists)
    lists = bytes([size & 127 | 128, size >> 7]) + lists
    cluster = text("theorem") + b"\6" + sha("row") + text(b"\4data") + lists + text(items) + text(rows)
    sums = formats.xx(cluster if summed is None else summed).to_bytes(8, "little"), hashlib.sha256(cluster).digest()[:16]
    tables = [words(5, 0) + sums[0] + words(0, 0, 0, 5) + sums[1] + bytes(48)]
    tables += [words(0, 0, 0) + sha(below) + words(4, 0, 0) + sha(named or rests) + bytes(44)]
    tables += [b"", words(0, 0) + sha(below) + bytes(40), words(0), b"", b"\0\0", b"datatheorem", b"{}"]
    index = b"APX1" + words(1, 9, *map(len, tables)) + b"".join(tables)
    index += formats.xx(index).to_bytes(8, "little")
    lines = ["antt-checked 98", "", "kernel k", f"module {name}", "part 1", *head, "shows 6", f"directory {len(index)}"]
    lines = [f"--@ {it}\n".encode() for it in [*lines, "reads complete 0 6"]]
    return sealed(lines, b"APT3\1" + cluster + index, *[b"ARD2\0\0"] * 2)


def record(checked, read, wrote, root="Rattle.x"):
    said = dict(checked=[checked], lines={checked: [False, None]}, read=sorted(map(hashed, read)), root=root, wrote=hashed(wrote))
    return json.dumps(said, separators=(",", ":")).encode() + b"\n"


def stamped(checker, *records, compiler=b"0123456789abcdef", axiom=b"x", value=b"value", sum_of=None, parts=None):
    """A file as the compiler stamps it. With `parts` it ends with an interface that carries these modules."""
    versions = b"rattle 1"
    head = b"rattle " + compiler + b" proof\n" + len(versions).to_bytes(8, "little") + versions
    head += b"RattleChecker " + checker + b" Tests.antt\nstd " + b"c" * 64 + b" List.antt\n\naxiom: " + axiom + b"\n\0"
    value = b"".join(records) + value
    value += hashlib.sha256(value if sum_of is None else sum_of).digest()[:8]
    if parts is None:
        return head + value
    table = b"floors\0" + len(parts).to_bytes(8, "little")
    for name, data in parts.items():
        table += len(name).to_bytes(8, "little") + name.encode() + len(data).to_bytes(8, "little")
    table += b"12345678"
    its = b"".join(parts.values())
    interface = f"{formats.xx(table):016x}{len(table):016x}".encode() + table + its + hashlib.sha256(its).digest()
    return head + value + b"\x10" + interface[:16] + b"lengthen" + interface + len(interface).to_bytes(8, "little")


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()

    def refuses(self, words, work, *given, **more):
        with self.assertRaises(ValueError) as caught:
            work(*given, **more)
        self.assertRegex(str(caught.exception), words)


class Comparison(Files):
    def check(self, a, c, name="x.contracts.records"):
        notes = compare.Notes()
        said = compare.compare_stamped(a, c, name, [OLD, NEW], notes)
        faults = [why for _, why in notes.faults()]
        if faults:
            raise ValueError(*faults)
        return said

    def test_records_may_differ_in_step(self):
        one = [record("below", [], "1"), record("above", ["1"], "2")]
        two = [record("below", [], "3"), record("above", ["3"], "4")]
        self.assertEqual(self.check(stamped(OLD, *one), stamped(NEW, *two)), ["records"])
        self.assertEqual(self.check(stamped(OLD, *one), stamped(NEW, *one)), [])
        folders = [record("f", [], it, root=f"the folders sha256:{hashed(it)}") for it in "12"]
        self.assertEqual(self.check(stamped(OLD, folders[0]), stamped(NEW, folders[1])), ["records"])

    def test_records_may_not_say_another_thing(self):
        one = [record("below", [], "1"), record("above", ["1"], "2"), record("third", ["1", "2"], "5")]
        others = {
            "read another interface": [record("below", [], "3"), record("above", ["4"], "4"), record("third", ["3", "4"], "6")],
            "one hash stands for two": [record("below", [], "3"), record("above", ["3"], "3"), record("third", ["3", "3"], "6")],
            "another thing.*checked": [record("below", [], "3"), record("other", ["3"], "4"), record("third", ["3", "4"], "6")],
            "another thing.*read": [record("below", [], "3"), record("above", [], "4"), record("third", ["3", "4"], "6")],
            "another thing.*root": [
                record("below", [], "3", root="y"),
                record("above", ["3"], "4"),
                record("third", ["3", "4"], "6"),
            ],
            "other (records|stamped bytes)": [record("below", [], "3"), record("above", ["3"], "4")],
        }
        for words, two in others.items():
            with self.subTest(words):
                self.refuses(words, self.check, stamped(OLD, *one), stamped(NEW, *two))
        self.refuses("no check here wrote", self.check, stamped(OLD, one[1]), stamped(NEW, one[1]))

    def test_nothing_else_may_differ(self):
        its = record("below", [], "1")
        good = stamped(OLD, its)
        for words, other in {
            "wrong checker": stamped(OLD, its),
            "other compiler": stamped(NEW, its, compiler=b"fedcba9876543210"),
            "files or axioms": stamped(NEW, its, axiom=b"y"),
            "other stamped bytes": stamped(NEW, its, value=b"Value"),
            "other checksum": stamped(NEW, its, sum_of=b"another"),
            "the checker in one": stamped(NEW, its).replace(b"RattleChecker ", b"RattleMeaning "),
            "compiler stamp": b"another" + stamped(NEW, its),
            "another form": stamped(NEW, its.replace(b'"root"', b'"Root"')),
        }.items():
            with self.subTest(words):
                self.refuses(words, self.check, good, other)
        self.assertEqual(self.check(b"passed\n", b"passed\n"), [])
        self.refuses("one build only", self.check, b"passed\n", b"")

    def test_carried_parts(self):
        def file(checker, *given, other="n", **more):
            return stamped(checker, parts={"m": part("m", *given, **more), other: part(other, *given)})

        def both(*given, **more):
            return self.check(one, file(NEW, *given, **more), "x.contracts")

        one = file(OLD, "1", "2")
        self.assertEqual(both("1", "2"), [])
        self.assertEqual(both("3", "2"), ["what carried items rest on"])
        self.assertEqual(both("3", "4"), ["what carried items rest on"])
        self.refuses("one hash stands for two", both, "3", "3")
        self.refuses("part's items", both, "3", "4", stated="another type")
        self.refuses("part's items", both, "3", "4", items="ITEMS")
        self.refuses("part's items", both, "3", "4", rows="ROWS")
        self.refuses("part's head", both, "3", "4", head=["holes [1]"])
        self.refuses("one hash stands for two", both, "3", "4", named="5")
        self.refuses("a cluster with a wrong checksum", both, "3", "4", summed=b"another")
        self.refuses("carries other modules", both, "3", "4", other="o")
        broken = file(NEW, "3", "4").replace(b"items", b"ITEMS", 1)
        self.refuses("AnTT seal mismatch", self.check, one, broken, "x.contracts")
        self.refuses("no interface at the end", self.check, one, broken[:-50] + broken[-49:], "x.contracts")
        its = compare.Stamped(one, True).carried["m"]
        body, notes = its[its.index(b"APT3") :], compare.Notes()
        index = body.index(b"APX1")
        for words, *given in [
            ("no part", b"APT4" + body[4:index], body[index:-12]),
            ("a part that ends too soon", body[: index - 1], body[index:-12]),
            ("a part of another length", body[:index] + b"1", body[index:-12]),
            ("no index", body[:index], body[index:-13]),
            ("an index with a wrong checksum", body[:index], body[index:-13] + b"1"),
        ]:
            with self.subTest(words):
                self.refuses(words, compare.Part, *given)
        # Three in the cluster, and in the index three and the two zeros that end its tables
        self.assertEqual(len(compare.Part(body[:index], body[index:-12]).whole), 8)
        self.refuses("no part that reads nothing", compare.compare_carried, its, module("m"), "m", notes)

    def files(self, **given):
        """Two builds, each with these files: name -> what A has and what C has"""
        roots, lists = [self.at / it for it in "AC"], ({}, {})
        for name, both in given.items():
            for root, listed, data in zip(roots, lists, both):
                if data is not None:
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    listed[name] = compare.digest(data)
        with contextlib.redirect_stdout(io.StringIO()):
            return roots, compare.compare_all(roots, *lists, [OLD, NEW])

    def test_one_difference_stops_no_other(self):
        below, above = record("below", [], "1"), record("above", ["1"], "2")
        cache = "x.theorem.cache/Rattle-x-crate-"
        good = {
            "x.contracts.records": (
                stamped(OLD, below, above),
                stamped(NEW, record("below", [], "3"), record("above", ["3"], "4")),
            ),
            cache + "goals.oantt": [module("Rattle-x-crate-goals")] * 2,
            cache + "needs-1.oantt": (module("Rattle-x-crate-needs-1"), module("Rattle-x-crate-needs-1", read=["two"])),
        }
        _, (found, kinds, stats) = self.files(**good)
        self.assertEqual(found.bad, [])
        self.assertEqual(list(kinds.values()), [["stamped", "records"], ["proofs that read another thing"]])
        self.assertEqual((stats["the same bytes"], stats["hashes that were paired"]), (1, 2))
        faults = {
            "a.contracts.records": (stamped(OLD, value=b"one"), stamped(NEW, value=b"two")),
            cache + "goals-2.oantt": (module("Rattle-x-crate-goals-2"), module("Rattle-x-crate-goals-2", read=["two"])),
            cache + "needs-2.oantt": (module("Rattle-x-crate-needs-2"), module("Rattle-x-crate-needs-2", body=b"other")),
            cache + "needs-3.oantt": (module("Rattle-x-crate-needs-3"), module("Rattle-x-crate-needs-3")[:-1] + b"!"),
            cache + "needs-4.oantt": (module("Rattle-x-crate-needs-4"), None),
            "x.theorem.cache/rests": (b"one", b"two"),
            "x.theorem.cache/broken.oantt": (b"one", b"two"),
        }
        roots, (found, _, _) = self.files(**good, **faults)
        self.assertEqual({it[0] for it in found.bad}, set(faults))
        with contextlib.redirect_stdout(io.StringIO()):
            compare.keep(self.at, roots, sorted(faults))
        unpacked = self.at / "differs.tar"
        unpacked.write_bytes(
            compare.subprocess.run(["zstd", "-dqc", "--long=31", self.at / "differs.tar.zst"], check=True, stdout=-1).stdout
        )
        with tarfile.open(unpacked) as tar:
            self.assertEqual(len(tar.getnames()), 2 * len(faults) - 1)
            self.assertEqual(tar.extractfile("C/a.contracts.records").read(), faults["a.contracts.records"][1])

    def test_nothing_compared_is_no_success(self):
        _, (found, _, _) = self.files()
        self.assertEqual(found.bad, [["all", "empty comparison"]])

    def test_list_of_outputs(self):
        log, events = self.at / "log", []
        log.write_text('{"targetLabel": "broken"')
        self.refuses("truncated", compare.outputs, log)
        for label in steps.LABELS:
            stem = label[2:].replace(":", "/")
            for phase in ("contracts", "typing", "theorem"):
                files = [f"{stem}.{phase}"]
                if phase == "theorem":
                    files += [f"{files[0]}.cache/Rattle-c-crate-{k}.oantt" for k in ("goals", "answers", "needs")]
                made = [dict(path="x/bin/" + f, digest=dict(hash="h")) for f in files]
                events.append(json.dumps(dict(targetLabel=label, mnemonic="Rattle" + phase.title(), actualOutputs=made), indent=2))
        log.write_text("".join(events))
        self.assertEqual(len(compare.outputs(log)[0]), 18)
        for words, bad in {"missing": events[:-1], "duplicate": events + events[:1], "missing action": []}.items():
            log.write_text("".join(bad))
            self.refuses(words, compare.outputs, log)


class Gathering(Files):
    """library/std has a slice of alloc's contracts in its contracts, and its theorem has none. Run 53248079954 stopped at it."""

    def lay(self, *given):
        """(folder, module, its imports, its items)"""
        files = {}
        for folder, name, imports, *body in given:
            path = self.at / "bin" / folder / f"{name}.oantt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data := module(name, imports, body=body[0] if body else b"items"))
            files[path.parent, name] = path, compare.digest(data)
        return files

    def gather(self, files, folder, name):
        inputs = self.at / f"inputs-{len(list(self.at.iterdir()))}"
        with contextlib.redirect_stdout(io.StringIO()):
            digests = kernels.gather(self.at / "bin", files, [(self.at / "bin" / folder, name)], inputs)
        self.assertEqual(digests.keys(), {it.name for it in inputs.iterdir()})
        return {(str(it.resolve().parent.relative_to(self.at / "bin")), it.name) for it in inputs.iterdir()}

    def test_each_step_has_its_own_slice(self):
        files = self.lay(
            ("std.theorem", "needs", ["std-contracts", "Prim.Nat"]),
            ("std.contracts", "std-contracts", [SLICE]),
            ("std.contracts", SLICE, ["piece'1"], b""),
            ("os.contracts", "os-contracts", [SLICE]),
            ("os.contracts", SLICE, ["piece'2"], b""),
            ("alloc.contracts", "piece'1", []),
            ("alloc.contracts", "piece'2", []),
        )
        slices = {("std.contracts", f"{SLICE}.1.oantt"), ("os.contracts", f"{SLICE}.2.oantt")}
        found = self.gather(files, "std.theorem", "needs")
        self.assertEqual({it[0] for it in found if it[1].startswith(SLICE)}, {"std.contracts"})
        self.assertIn(("alloc.contracts", "piece'1.1.oantt"), found)
        self.assertNotIn(("alloc.contracts", "piece'2.1.oantt"), found)
        files |= self.lay(("std.theorem", "needs", ["std-contracts", "os-contracts"]))
        found = self.gather(files, "std.theorem", "needs")
        self.assertEqual(len([it for it in found if it[1].startswith(SLICE)]), len(slices))
        self.assertIn(("alloc.contracts", "piece'2.1.oantt"), found)

    def test_a_slice_of_another_step_is_no_input(self):
        files = self.lay(("std.theorem", "needs", [SLICE]), ("std.contracts", SLICE, []))
        self.refuses("isn't in the folder", self.gather, files, "std.theorem", "needs")

    def test_missing_ambiguous_and_changed(self):
        self.refuses("missing input", self.gather, self.lay(("a", "m", ["n"])), "a", "m")
        several = self.lay(("a", "m", ["n"]), ("b", "n", [], b"1"), ("c", "n", [], b"2"))
        self.refuses("several contents", self.gather, several, "a", "m")
        alike = self.lay(("a", "m", ["n"]), ("b", "n", [], b"1"), ("c", "n", [], b"1"))
        self.assertEqual(len(self.gather(alike, "a", "m")), 2)
        (self.at / "bin/c/n.oantt").write_bytes(b"another")
        (self.at / "bin/b/n.oantt").write_bytes(b"another")
        self.refuses("changed since", self.gather, alike, "a", "m")

    def test_charges(self):
        log = self.at / "log"
        names = ["Prim.a", "m.a", "m-crate-needs.piece'4.b.c", "RattleChecker.t"]
        own, required = {"m", "m-crate-needs.piece'4"}, {"RattleChecker.t"}
        sample = "begin-check\n" + "".join(f"charge\t0\t{v}\t{n}\n" for n, v in zip(names, [2, 3, 5, 7]))
        log.write_text(sample + sample)
        self.assertEqual(kernels.charges(log, own, required)["own_steps"], 8)
        self.assertEqual(kernels.charges(log, own, required, ("imports", "theorem", "checker"))["each"], {"m.a": 3})
        self.refuses("missing checker proofs", kernels.charges, log, own, {"RattleChecker.missing"})
        log.write_text(sample + "begin-check\n")
        self.refuses("empty charges", kernels.charges, log, own, required)


class Steps(Files):
    def report(self, crate, elab, kernel):
        row = " ".join(map(str, [1, 0, 5, 3, 4, 0, elab, kernel] + [0] * 8))
        lines = [f"proof-family-v1 4 begin {crate} 2 0 10 6"]
        lines += [f"proof-family-v1 4 {family} {row}" for family in ("needs.callee", "needs.lemma")]
        return [*lines, "proof-family-v1 4 end"]

    def test_reports(self):
        label, report = steps.LABELS[0], self.report("core", 10, 8)
        text = "\n".join(report)
        contracts = f"INFO: From Checking the contracts of {label}:\n{text}\n"
        block = contracts.replace("contracts", "theorem")
        self.assertEqual(steps.families(steps.theorem(contracts + block, label), "core")["needs.lemma"]["elab"], 10)
        self.refuses("missing or duplicated", steps.theorem, contracts, label)
        self.refuses("missing or duplicated", steps.theorem, block + block, label)
        for bad in (report[:-1], report[1:], report[:1] + report[2:], report[:2] + report[1:]):
            self.refuses("report|lemmas|header|duplicate", steps.families, "\n".join(bad), "core")

    def collect(self, leave_out=None, **other):
        """`other`: the steps of C"""
        each = {f"RattleCheckerTests.Refusals.{it}": 50 for it in steps.NUMBERED}
        given = {"kernel": 7, "new": 90, "late": 60, "tests": "t\n"} | other
        for arm in "AC":
            text = ""
            for label in steps.LABELS:
                crate = label.split(":")[1]
                report = "\n".join(self.report(crate, 10, given["kernel"] if arm == "C" else 8))
                text += f"INFO: From Checking the theorem of {label}:\n{report}\n"
                for kernel in ("new", "proved"):
                    found = dict(own_steps=given["new"] if arm == "C" else 100)
                    (self.at / f"{arm}-{crate}-{kernel}.json").write_text(json.dumps(found))
            for kernel in ("new", "proved"):
                found = dict(each=each | {"RattleCheckerTests.Refusals.late": given["late"] if arm == "C" else 40})
                (self.at / f"{arm}-tests-{kernel}.json").write_text(json.dumps(found))
            (self.at / f"{arm}.families.gz").write_bytes(gzip.compress(text.encode()))
            (self.at / f"{arm}.tests").write_text(given["tests"] if arm == "C" else "t\n")
        if leave_out:
            (self.at / leave_out).unlink()
        with contextlib.redirect_stdout(said := io.StringIO()):
            bad = steps.collect(self.at)
        return bad, said.getvalue()

    def test_collect(self):
        bad, said = self.collect()
        self.assertEqual(bad, [])
        for line in (
            r"core, Judge: 100 > 90, -10",
            r"std, the kernel in the build: 16 > 14",
            r"Refusals\.late: 40 > 60, \+20 \(\+50",
        ):
            self.assertRegex(said, line)
        for name in steps.NUMBERED:
            self.assertRegex(said, rf"Refusals\.{name}: 50 > 50")

    def test_collect_says_what_is_missing_and_goes_on(self):
        bad, said = self.collect("C-std-proved.json")
        self.assertEqual(len(bad), 1)
        self.assertRegex(bad[0], re.escape("C-std-proved.json"))
        self.assertRegex(said, "resolve, Proved: 100 > 90")
        self.assertRegex(self.collect("A.families.gz")[0][0], "A the reports")
        self.assertRegex(self.collect(tests="other\n")[0][0], "same tests")


if __name__ == "__main__":
    unittest.main()
