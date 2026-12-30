#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Whether a recheck reads the same files as the build that it rechecks.

The scripts here read BUILD files as text, and for-target.sh lays out a tree for another target. Bazel decides the same by
itself. This compares the two for each target and program: the libraries of the logic, the crates, what each needs, and the
files of each. It checks no proof and builds nothing. BAZEL names the command, and BAZEL_OPTIONS more options for it.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECHECK = "bootstrap/recheck"
SMALL_COMPILER = {
    "x86_64-linux": "compiler/cli/verified",
    "aarch64-linux": "targets/aarch64-linux/verified",
    "aarch64-macos": "targets/aarch64-macos/verified",
}
PROGRAMS = ["tests/programs/cat", "tests/programs/counter", "tests/programs/head", "tests/programs/inputs/variable"]
PARTS = ["src", "specs", "lemmas", "proofs"]
# The sources that a rule makes, with where a recheck that is given a file of MIR has them from. This can't compare them, so
# a new one needs somebody to look whether both ways give the same file.
MADE = {
    "//compiler/backend/abi/tables/listings:table_listings_source": "generate_sources, by the rule's own command",
    "//compiler/cli/source-hash:source": "Bazel, for another target, since the hash covers the files' names (README.md)",
    "//targets/aarch64-linux/plain-build:names": "for-target.sh, by the rule's own script",
}
# Of those, what for-target.sh has made by now. The others lie in no folder of the tree yet.
IN_TREE = ["//targets/aarch64-linux/plain-build:names"]


def folder_of(label):
    return label.removeprefix("//").split(":")[0]


class Bazel:
    """What Bazel would build for these programs."""

    def __init__(self, target, library, loads, programs):
        # Most programs have that logic by default, and Bazel leaves out all such dependencies, since the compiler is one too.
        wanted = " + ".join(f"//{it}" for it in [*programs, "bazel:checked_linux_logic"])
        command = [
            *os.environ.get("BAZEL", "bazelisk").split(), "cquery", *os.environ.get("BAZEL_OPTIONS", "").split(),
            f"--define=target={target}", f"--define=library={library}", f"--define=loads={loads}",
            "--notool_deps", "--noimplicit_deps", "--output=jsonproto", "--noshow_progress",
            f"deps({wanted})",
        ]  # fmt: skip
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if done.returncode != 0:
            sys.exit(f"{done.stderr}\nerror: Bazel can't say what {wanted} needs for {target}")
        self.rules, self.made = {}, set()
        for result in json.loads(done.stdout or "{}").get("results", []):
            if "rule" in result["target"]:
                rule = result["target"]["rule"]
                values = {"class": rule["ruleClass"], "makes": rule.get("ruleOutput", [])}
                for it in rule["attribute"]:
                    if "labelKeyedStringDictValue" in it:
                        values[it["name"]] = {pair["key"]: pair["value"] for pair in it["labelKeyedStringDictValue"]}
                    else:
                        values[it["name"]] = it.get("stringListValue", it.get("stringValue"))
                self.rules[rule["name"]] = values
        missing = [it for it in programs if f"//{it}:{it.rsplit('/', 1)[-1]}" not in self.rules]
        if missing or not self.libraries():
            sys.exit(f"error: Bazel's answer for {target} lacks {missing or 'the logic'}, so there is nothing to compare")

    def actual(self, label):
        while self.rules.get(label, {}).get("class") == "alias":
            label = self.rules[label]["actual"]
        return label

    def files(self, label):
        """The files that a label stands for, by their path in the package that they are for. A made one is MADE."""
        rule = self.rules.get(self.actual(label))
        if not rule:
            package, path = label.rsplit(":", 1)
            found = ROOT / folder_of(package) / path if label.startswith("//") else None
            return {path.removeprefix("generated/"): found}
        if rule["class"] == "filegroup":
            return self.all_files(rule.get("srcs"))
        if rule["class"] != "_laid_out":
            self.made.add(self.actual(label))
            if self.actual(label) not in IN_TREE:
                return {}
            return {it.rsplit(":", 1)[1].removeprefix("generated/"): MADE for it in rule["makes"]}
        folders = tuple(rule["folders"])
        chosen = self.files(rule["shared"])
        if rule.get("only") or self.is_other(rule):
            chosen = {path: file for path, file in chosen.items() if path in (rule.get("only") or [])}
        chosen = {path: file for path, file in chosen.items() if path not in (rule.get("without") or [])}
        chosen |= self.all_files(rule.get("own"))
        chosen |= {path: file for path, file in self.all_files(rule.get("choice")).items() if path in chosen}
        return {path: file for path, file in chosen.items() if path.startswith(folders)}

    def is_other(self, rule):
        return rule.get("is_other") == "true"

    def all_files(self, labels):
        found = {}
        for label in labels or []:
            found |= self.files(label)
        return found

    def crates(self, program):
        """What each crate below the program needs, and its files."""
        needs, files = {}, {}

        def visit(label):
            label = self.actual(label)
            rule = self.rules[label]
            if label in needs or "root" not in rule:
                return
            needs[label] = {self.actual(dep) for dep in rule.get("deps") or []}
            files[label] = self.all_files([*(rule.get("srcs") or []), *(rule.get("specs") or []), *(rule.get("proofs") or [])])
            for dep in needs[label]:
                visit(dep)

        name = program.rsplit("/", 1)[-1]
        visit(f"//{program}:{name}")
        return needs, files

    def libraries(self):
        """Each library's rule, by the name that proofs know it by."""
        return {
            name: self.actual(label)
            for rule in self.rules.values()
            if rule["class"] == "logic"
            for label, name in (rule.get("libraries") or {}).items()
        }


def is_code(path):
    return path.suffix in [".antt", ".rt"]


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class Scripts:
    """What the scripts take from a tree."""

    def __init__(self, tree):
        self.tree = tree

    def run(self, command, *arguments):
        done = subprocess.run(
            ["bash", "-c", f"source bootstrap/steps.sh; {command}", "bash", *arguments],
            cwd=self.tree, capture_output=True, text=True, check=True,
        )  # fmt: skip
        return done.stdout.split()

    def crates(self, program):
        return self.run('crates "$1"', program)

    def needs(self, crate):
        return self.run('dependencies "$1"', crate)

    def libraries(self):
        """Where claim.sh finds each library."""
        text = (self.tree / RECHECK / "claim.sh").read_text()
        start = text.index("$(find -L")
        command = text[start + 2 : text.index("while read", start)].replace("$root", str(self.tree))
        found = {}
        command = "\n".join(line.split(" #")[0] for line in command.splitlines()).strip().removesuffix("|")
        for file in self.run(command):
            name = json.loads(Path(file).read_text())["name"]
            found.setdefault(name, []).append(Path(file).parent)
        return found


def compare(where, tree, bazel, programs):
    """Every difference, each as a line."""
    scripts = Scripts(tree)
    faults, libraries, crates = [], 0, 0

    def fault(text):
        faults.append(f"{where}: {text}")

    def same_files(what, theirs, folder, parts):
        ours = {str(file.relative_to(folder)): file for part in parts for file in (folder / part).rglob("*") if is_code(file)}
        theirs = {path: file for path, file in theirs.items() if is_code(Path(path))}
        for path in sorted(ours.keys() | theirs.keys()):
            if path not in ours:
                fault(f"{what} has no {path}")
            elif path not in theirs:
                fault(f"{what} has {path}, which Bazel leaves out")
            elif theirs[path] is MADE:
                continue
            elif theirs[path] and digest(ours[path]) != digest(theirs[path]):
                fault(f"{what} has another {path} than {theirs[path].relative_to(ROOT)}")

    placed = scripts.libraries()
    for name, folders in sorted(placed.items()):
        if len({folder.resolve() for folder in folders}) > 1:
            fault(f"two libraries are named {name}: {', '.join(str(it.relative_to(tree)) for it in folders)}")
    for name, label in sorted(bazel.libraries().items()):
        rule = bazel.rules[label]
        if name not in placed:
            fault(f"claim.sh doesn't find the library {name}")
            continue
        folder = placed[name][0]
        project = json.loads((folder / "antt-project.json").read_text())
        sources = (folder / project.get("src", "src")).resolve()
        if not sources.exists() and "build" in sources.parts:
            continue  # ../mounts/generate.sh makes it, and compares it with the sums of the files that it comes from
        files = {path.split("src/", 1)[-1]: file for path, file in bazel.all_files(rule["srcs"]).items()}
        same_files(name, files, sources, ["."])
        libraries += 1
        for other, path in project.get("mounts", {}).items():
            mounted = (folder / path).resolve()
            if not (mounted / "antt-project.json").exists():
                fault(f"{name} mounts {other} from {path}, where no library is")
            elif other in placed and mounted != placed[other][0].resolve():
                fault(f"{name} mounts {other} from {mounted}, and claim.sh takes {placed[other][0]}")

    for program in programs:
        needs, files = bazel.crates(program)
        ours = scripts.crates(program)
        by_folder = {folder_of(label): label for label in needs}
        for crate in sorted({folder_of(it) for it in ours} - by_folder.keys()):
            fault(f"{program} needs no {crate}, but steps.sh takes it")
        for crate in sorted(by_folder.keys() - {folder_of(it) for it in ours}):
            fault(f"{program} needs {crate}, and steps.sh leaves it out")
        for crate in ours:
            label = by_folder.get(folder_of(crate))
            if not label:
                continue
            taken = {folder_of(it) for it in scripts.needs(crate)} - {folder_of(crate)}
            wanted = {folder_of(it) for it in needs[label]}
            for it in sorted(taken - wanted):
                fault(f"{crate} needs no {it}, but steps.sh takes it")
            for it in sorted(wanted - taken):
                fault(f"{crate} needs {it}, and steps.sh leaves it out")
            same_files(crate, files[label], tree / folder_of(crate), PARTS)
            crates += 1
    for label in sorted(bazel.made - MADE.keys()):
        fault(f"a rule makes {label}, and this doesn't know where a recheck has that from")
    if not libraries or (programs and not crates):
        fault("nothing was compared")
    print(f"{where}: {libraries} libraries and {crates} crates compared, {len(bazel.made)} made sources, {len(faults)} differences")
    return faults


def main():
    faults = []
    with tempfile.TemporaryDirectory() as work:
        for target in ["x86_64-linux", "aarch64-linux", "aarch64-macos"]:
            system = target.split("-")[1]
            cases = [("linux", [SMALL_COMPILER[target]] if target in SMALL_COMPILER else [])]
            cases = [(system, PROGRAMS), *cases] if system != "linux" else [("linux", PROGRAMS + cases[0][1])]
            for loads in ["plain"] if target == "x86_64-linux" else ["plain", "ordered"]:
                for library, programs in cases:
                    tree = ROOT
                    if target != "x86_64-linux":
                        out = Path(work).resolve() / f"{target}-{library}-{loads}"
                        subprocess.run(["bash", ROOT / RECHECK / "for-target.sh", target, library, out, loads], check=True)
                        tree = out / "rattle"
                    where = f"{target} on {library} with {loads} loads"
                    faults += compare(where, tree, Bazel(target, library, loads, programs), programs)
    print("\n".join(faults))
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
