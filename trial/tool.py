#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""tool.py COMMAND ARGUMENT...

name ORDINARY MADE RESULT      an image with the build ID of the ordinary one, so that both compilers take the same inputs. Only for this run.
made_of RECORD WORKSPACE CHANGED   Cargo's record of what an image is made from has the older ones of these changed files, and nothing from elsewhere.
fault FILE OLD NEW             changes one place of a file, which has to be there once.
command AQUERY STEP RESULT     the command of the one such step that Bazel lists.
argv COMMAND COMPILER OUTPUT [OPTION...]   it with another compiler and output, each word ended by a zero byte.
env COMMAND                    its variables, likewise.
labels SHARES MOST             the compiler's crates in that table that take less than so many seconds.
kinds BIN RESULT LABEL...      which kinds of module files the theorem steps left, and which of them no step has that always keeps its files.
rounds FOLDER RESULT           what each kind of step took in each round of `others`, and how the older compiler and the new one compare.
summary FOLDER LSCPU           the processor's name, what each run took, how the pairs compare, and the shares of the functions that changed.
"""
import collections
import gzip
import json
import re
import struct
import sys
from pathlib import Path

ALWAYS = tuple(f"//compiler/{it}" for it in ("antt:antt", "base:base", "encoding:encoding", "proving/derivation:derivation"))


def need(ok, why):
    if not ok:
        raise SystemExit(f"error: {why}")


def build_id(data):
    """Where the 20 bytes of the build ID are in a little-endian ELF file of 64 bits."""
    need(data[:6] == b"\x7fELF\x02\x01", "not such an ELF file")
    (table,) = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    found = set()
    for i in range(count):
        kind, _, offset, _, _, length = struct.unpack_from("<IIQQQQ", data, table + i * size)
        at, end = offset, offset + length
        while kind == 4 and at + 12 <= end:
            name, desc, note = struct.unpack_from("<III", data, at)
            start = at + 12 + (name + 3) // 4 * 4
            if note == 3 and data[at + 12 : at + 12 + name] == b"GNU\0":
                need(desc == 20, "another kind of build ID")
                found.add(start)
            at = start + (desc + 3) // 4 * 4
    need(len(found) == 1, f"{len(found)} build IDs")
    return found.pop()


def name(ordinary, made, result):
    old, new = Path(ordinary).read_bytes(), bytearray(Path(made).read_bytes())
    a, b = build_id(old), build_id(new)
    need(old[a : a + 20] != new[b : b + 20], "the other sources changed nothing")
    new[b : b + 20] = old[a : a + 20]
    Path(result).write_bytes(new)
    Path(result).chmod(0o755)


def made_of(record, workspace, changed):
    here, (_, _, names) = Path(workspace).resolve(), Path(record).read_text(encoding="utf-8").partition(": ")
    files = {Path(it.replace("\\ ", " ")).resolve() for it in re.split(r"(?<!\\)\s+", names) if it}
    outside = sorted(str(it) for it in files if not it.is_relative_to(here))
    need(not outside, f"the image is made from what isn't in the workspace: {outside}")
    changed = [*Path(changed).read_text(encoding="utf-8").split(), *(f"{it}/src/lib.rs" for it in ("antt/crates/antt-elab", "rattle/compiler/antt-facade"))]
    need(len(changed) > 5, f"only these files changed: {changed}")
    for it in changed:
        need((here / "older" / it).resolve() in files, f"the older {it} isn't in the image")
        new = here / it.replace("rattle/compiler/antt-facade/", "facade/")
        need(new.is_file() and new.resolve() not in files, f"this commit's {it} is in the older image")
    print(f"made of {len(files)} files, with the older ones of {', '.join(sorted(changed))}")


def fault(file, old, new):
    text = Path(file).read_text(encoding="utf-8")
    need(text.count(old) == 1, f"{file} has {old!r} {text.count(old)} times")
    Path(file).write_text(text.replace(old, new), encoding="utf-8")


def command(query, step, result):
    actions = [it for it in json.loads(Path(query).read_text(encoding="utf-8"))["actions"] if it["arguments"][1] == step]
    need(len(actions) == 1, f"{len(actions)} {step} steps")
    words = actions[0]["arguments"]
    need(words.count("--output") == 1 and words.count("--untracked") == (step != "typing"), words[:6])
    need(not any(word.startswith("@") or word.endswith(".params") for word in words), "a word that stands for a file")
    need("--trial" not in words and "--no-module-files" not in words, "not the step of an ordinary build")
    env = {it["key"]: it.get("value", "") for it in actions[0].get("environmentVariables", [])}
    Path(result).write_text(json.dumps({"words": words, "env": env}, indent=1), encoding="utf-8")


def put(words):
    sys.stdout.write("".join(word + "\0" for word in words))


def argv(file, compiler, output, *more):
    words = json.loads(Path(file).read_text(encoding="utf-8"))["words"]
    words[0] = compiler
    words[words.index("--output") + 1] = output
    at = words.index("--untracked") if more else len(words)  # where proofs.bzl puts the option
    put(words[:at] + list(more) + words[at:])


def env(file):
    put(f"{key}={value}" for key, value in json.loads(Path(file).read_text(encoding="utf-8"))["env"].items())


def labels(shares, most):
    table = {label: seconds for group in json.loads(Path(shares).read_text(encoding="utf-8")) for label, seconds in group.items()}
    chosen = sorted(label for label, seconds in table.items() if label.startswith("//compiler/") and seconds < int(most))
    need(set(ALWAYS) <= set(chosen), "a crate that always has files isn't among them")
    print("\n".join(chosen))


def kind(crate, file):
    """What made a module and in what form: `crate-needs.piece'#` of `Rattle-CRATE-crate-needs.piece'100`."""
    file = file.removesuffix(".oantt")
    where, _, rest = file.partition("/")
    if rest and where != "long":
        return f"in {where}/"
    top, own, tail = [*(rest or file).split("-", 2), "", ""][:3]
    form = re.sub(r"\d+(_\d+)*", "#", tail)
    if top != "Rattle":  # RattleGathered-CRATE-STEP-BELOW-LIBRARY, RattlePassed-CRATE-BELOW-LIBRARY
        *step, below, library = ["", *form.split("-")]
        return " ".join(filter(None, [top, *step, below and "of a crate below:", library]))
    if own != crate:
        return f"of a crate below: {form}"
    library = re.match(r"((crate-)?[a-z_]+)(.*)", tail)
    need(library, f"a module with another kind of name: {file}")
    # After a dot comes a file of the author, or a piece of what the compiler wrote.
    by_hand = library[1] in ("specs", "crate-invariants", "crate-proofs", "crate-impls", "crate-impl_proofs")
    by_hand = by_hand or re.match(r"\.(?!(piece|layer)')", library[3])
    return f"{library[1]}, a file of the author" if by_hand else form

def kinds(bin_folder, result, *names):
    """The other steps of a crate always keep their files, so what they write counts as kept too."""

    def written(label, step):
        package, crate = label.removeprefix("//").split(":")
        folder = Path(bin_folder) / package / f"{crate}.{step}.cache"
        return collections.Counter(kind(crate.partition(".")[0], str(file.relative_to(folder))) for file in folder.rglob("*.oantt"))

    of = {label: written(label, "theorem") for label in names}
    for label, found in of.items():
        need(found, f"no module files of {label}")
    others = sum((written(label, step) for label in names for step in ("contracts", "typing")), collections.Counter())
    every = sum(of.values(), collections.Counter())
    always = sum((of[label] for label in ALWAYS), collections.Counter())
    lacking = {it: [n, next(label for label in names if it in of[label])] for it, n in every.most_common() if it not in always}
    nowhere = {it: found for it, found in lacking.items() if it not in others}
    out = {"files": sum(every.values()), "kinds": len(every), "only_in_other_steps": sorted(lacking.keys() - nowhere), "nowhere_kept": nowhere}
    Path(result).write_text(json.dumps(out | {"always": {label: of[label] for label in ALWAYS}}, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


CHANGED = {
    "looking for a generated name": r"a:elab::token::Tokens::(?!core)|token::place_among",
    "copying a group": r"instances_written_in.*;[^;]*Scoped::core::clone",
    "dropping groups": r"drop_glue::a:elab::scope::scoped::Scoped",
    "instances_written_in, with all below it": r"admit::Elaborating::instances_written_in",
    "making and writing files": r"a:elab::artifact::(write|content_of|interface_of)\b|a:elab::atomic_write",
}


def compared(out, one, other):
    """Two runs of each, evenly about the middle, so that a machine that gets slower doesn't count for either."""
    pairs = [(out[f"{one}-{k}"], out[f"{other}-{k}"]) for k in (1, 2)]
    sums = {key: [sum(row[key] for row in rows) for rows in zip(*pairs)] for key in ("cpu_s", "clock_s")}
    return {key: {"seconds": [round(a / 2, 1), round(b / 2, 1)], "less_percent": round(100 * (1 - b / a), 2), "each_pair": [round(100 * (1 - y[key] / x[key]), 2) for x, y in pairs]} for key, (a, b) in sums.items()}


def rounds(folder, result):
    """The processor seconds of each kind of step in each round of `others` so far, as Bazel counted them."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/ci"))
    import proof_costs

    found = {}
    for name in ("old", "new", "all"):
        file = Path(folder) / f"{name}.events"
        if file.exists():
            with file.open(encoding="utf-8") as lines:
                found[name] = {kind: row for kind, row in proof_costs.kinds(map(json.loads, lines)).items() if kind.startswith("Rattle") and row[0]}
            need("RattleTheorem" in found[name], f"Bazel says nothing of the theorem steps of {name}")
    out = {"steps_and_seconds": found}
    if "new" in found:
        both = {kind: (row, found["new"].get(kind, (0, None))) for kind, row in found["old"].items()}
        out["new than old"] = {
            kind: {"steps": [a[0], b[0]], "seconds": [a[1], b[1]], "less": round(a[1] - b[1], 1), "less_percent": round(100 * (1 - b[1] / a[1]), 2)}
            for kind, (a, b) in both.items()
            if a[1] and b[1] is not None
        }
        need({"RattleTheorem", "RattleContracts", "RattleTyping"} <= out["new than old"].keys(), "no processor seconds of the three kinds of step")
    Path(result).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


def summary(folder, lscpu):
    out = {}
    for file in sorted(Path(folder).glob("*.usage")):
        clock, user, system, memory, status = file.read_text().splitlines()[-1].split(",")
        cpu = round(float(user) + float(system), 2)
        out[file.stem] = dict(clock_s=float(clock), cpu_s=cpu, system_s=float(system), peak_mib=int(memory) // 1024, status=int(status))
        stacks = file.with_suffix(".folded.gz")
        if stacks.exists():
            shares, whole = collections.Counter(), 0
            for line in gzip.open(stacks, "rt"):
                stack, _, n = line.rpartition(" ")
                whole += int(n)
                shares.update({what: int(n) for what, words in CHANGED.items() if re.search(words, stack)})
            out[file.stem]["samples"] = {"all": whole, **shares}
    (processor,) = re.findall(r"(?m)^Model name: *(.+)$", Path(lscpu).read_text(encoding="utf-8"))
    told = {"processor": processor, "runs": out}
    for step in ("", "contracts-", "typing-"):
        for one, other in (("before", "after"), ("after", "without"), ("before", "without")):
            if all(f"{step}{it}-{k}" in out for it in (one, other) for k in (1, 2)):
                told[f"{step}{other} than {one}"] = compared(out, step + one, step + other)
    print(json.dumps(told, indent=1))


if __name__ == "__main__":
    done = {it.__name__: it for it in (name, made_of, fault, command, argv, env, labels, kinds, rounds, summary)}
    need(sys.argv[1:2] and sys.argv[1] in done, __doc__)
    done[sys.argv[1]](*sys.argv[2:])
