# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How variants.sh runs a step, shares a dependency and cleans up after a program, with a stand-in for the compiler."""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from shards_for_tests import line, variant_shards

SCRIPT = Path(__file__).resolve().parents[2] / "rattle/tests/programs/variants.sh"


def function(name):
    text = SCRIPT.read_text(encoding="utf-8")
    return re.search(rf"^{name}\(\) \{{\n.*?^\}}$", text, re.MULTILINE | re.DOTALL)[0]


class Variants(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name).resolve()
        for name in ("out", "original", "programs"):
            (self.work / name).mkdir()

    def bash(self, command, compiler="exit 0"):
        """Runs the command after the script's own functions, with the script's options."""
        functions = [function(name) for name in ("step", "note_step", "own", "note_program", "in_copy")]
        stub = self.work / "rattle"
        stub.write_text(f"#!/bin/bash\necho ran >> {self.work}/ran\n{compiler}\n", encoding="utf-8")
        stub.chmod(0o755)
        names = f"work={self.work} here={self.work}/programs out={self.work}/out RATTLE={stub} standard=core program=x"
        lines = [names, "declare -a unproved=()", *functions, command]
        return subprocess.run(["bash", "-euo", "pipefail", "-c", "\n".join(lines)], capture_output=True, text=True, check=False)

    def times(self):
        return (self.work / "times").read_text(encoding="utf-8").splitlines()

    def test_a_step_ends_as_the_compiler_does(self):
        for compiler, status in (("exit 0", 0), ("echo 'error: no' >&2; exit 7", 7)):
            with self.subTest(status=status):
                ran = self.bash("step theorem 0", compiler)
                self.assertEqual(ran.returncode, status)
                self.assertEqual(ran.stderr, "error: no\n" if status else "")
                self.assertRegex(self.times()[-1], rf"\tstep=theorem\tstatus={status}\telapsed=[\d.]+\tuser=[\d.]+\tsystem=")
        self.assertEqual(len(self.times()), 2)

    def test_a_step_that_never_ran_has_failed(self):
        (self.work / "time").mkdir()  # so the file for the time can't be opened, as on a full disk
        ran = self.bash("step theorem 0 && echo passed")
        self.assertFalse((self.work / "ran").exists())
        self.assertNotEqual(ran.returncode, 0)
        self.assertNotIn("passed", ran.stdout)

    def test_a_killed_compiler_is_in_the_errors_and_not_in_the_times(self):
        ran = self.bash("step theorem 0", "kill -KILL $$")
        self.assertEqual(ran.returncode, 137)
        self.assertIn("Killed", ran.stderr)
        self.assertEqual(len(self.times()), 1)
        self.assertRegex(self.times()[0], r"\tstatus=137\telapsed=[\d.]+\t")

    def test_what_a_program_made_goes_even_if_nothing_can_be_noted(self):
        for full in (False, True):
            with self.subTest(full=full):
                name = f"program{int(full)}"
                times = self.work / name / "times"
                if full:
                    times.mkdir(parents=True)
                ran = self.bash(f'check_{name}() {{ echo large > "$out/made"; }}\nin_copy {name}')
                self.assertIn(f"{name} took ", ran.stdout)
                self.assertTrue((self.work / name / "passed").exists())
                self.assertFalse((self.work / name / "out").exists())
                if not full:
                    self.assertRegex(times.read_text(encoding="utf-8"), rf"\tprogram={name}\tstatus=0\telapsed=\d+\n")

    def test_a_shard_says_what_it_finished(self):
        for passed in ("a", "c"):
            (self.work / passed).mkdir()
            (self.work / passed / "passed").touch()
        for programs, finished in (("a b c", ["a", "c"]), ("b", []), ("", [])):
            settings = f"programs='{programs}' wanted=2/4 shard=1 shards=4"
            ran = self.bash("\n".join([function("note_shard"), settings, "note_shard"]))
            self.assertEqual((ran.returncode, ran.stdout), (0, line("2/4", 2, 4, *finished) + "\n"), ran.stderr)
            self.assertEqual(variant_shards.said([ran.stdout.strip("\n")])[0]["programs"], finished)


class Shared(unittest.TestCase):
    """What a series of edits to one client shares: here `boxes`, with its dependency `arena`."""

    # Bash 3.2 has no names as indices. To it these are two variables, and so the numbers 1 and 2.
    NAMES = """
        boxes=1 arena=2 depends_on=([1]=arena) sliced=([2]=--sliced) unproved=() theorem_options=(--more)
        standard=core program=x fixed=
        below() { echo core; [[ $1 == arena ]] || echo arena; }
        library() { echo core; }
        antt_files() { :; }
        proving_step() { step "$@"; }
        ran() { grep -c "^$1$" "$work/ran"; }
    """
    # It adds to what it has checked before. `count` says how often this step of this crate has run.
    COMPILER = """#!/bin/bash
        step=$1
        while [[ $1 != --output ]]; do shift; done
        output=$2 made=${2##*/}
        echo "$made" >> WORK/ran
        count=$(grep -c "^$made$" WORK/ran)
        PLANT
        echo "$step" > "$output"
        case $step in
            contracts) for it in below layouts records; do echo "$it" > "$output.$it"; done ;;
        esac
        mkdir -p "$output.cache"
        echo "$count" >> "$output.cache/Lib.oantt"
    """
    STEPS = ("interface", "codegen-interface", "contracts", "theorem", "typing")
    OUTPUTS = (*STEPS, "contracts.below", "contracts.layouts", "contracts.records")

    def run_with(self, command, plant=""):
        """Runs the command after the script's own functions. `plant` is what the stand-in does before it writes anything."""
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder).resolve()
            for name in ("original/arena/src/lib.rt", "programs/arena/src/lib.rt", "programs/boxes/src/main.rt"):
                (work / name).parent.mkdir(parents=True)
                (work / name).write_text("fn it() {}\n", encoding="utf-8")
            for name in ("built", "out"):
                (work / name).mkdir()
            for name in ("interface", "codegen-interface", "contracts", "contracts.below", "contracts.layouts"):
                (work / f"built/core.{name}").write_text(f"core's {name}\n", encoding="utf-8")
                (work / f"out/core.{name}").symlink_to(work / f"built/core.{name}")
            stub = work / "rattle"
            stub.write_text(self.COMPILER.strip().replace("PLANT", plant).replace("WORK", str(work)), encoding="utf-8")
            stub.chmod(0o755)
            lines = [f"work={work} here={work}/programs out={work}/out built={work}/built RATTLE={stub}", self.NAMES]
            names = ("outputs", "step", "note_step", "own", "build_crate", "fix_dependency", "still_fixed")
            lines += [function(name) for name in (*names, "note_program", "in_copy")]
            return subprocess.run(
                ["bash", "-euo", "pipefail", "-c", "\n".join([*lines, command])], capture_output=True, text=True, check=False
            )

    def second(self, output, action):
        """Has the stand-in do that when it makes this output of `arena` for the second time."""
        return f"[[ $made$count != arena.{output.partition('.')[0]}2 ]] || {action}"

    def test_a_client_reads_what_two_builds_made_alike(self):
        clients = "build_crate boxes; build_crate boxes; ran arena.theorem; ran boxes.theorem"
        ran = self.run_with(f'fix_dependency arena; {clients}; cat "$out"/arena.*.cache/*')
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        # The second build goes on from the modules that the first checked.
        self.assertEqual(ran.stdout.split(), ["2", "2"] + ["1", "2"] * len(self.STEPS))

    def test_the_second_build_makes_every_file_itself(self):
        for step in self.STEPS:
            with self.subTest(step=step):
                ran = self.run_with("fix_dependency arena; echo shared", self.second(step, "exit 0"))
                self.assertNotEqual(ran.returncode, 0, "it took the first build's file for the second's")
                self.assertIn(f"the second build of arena didn't make arena.{step}", ran.stdout)
                self.assertNotIn("shared", ran.stdout)

    def test_both_builds_make_the_same_bytes(self):
        for name in self.OUTPUTS:
            with self.subTest(name=name):
                plant = f"""trap 'echo more >> "${{output%/*}}/arena.{name}"' EXIT"""
                ran = self.run_with("fix_dependency arena; echo shared", self.second(name, plant))
                self.assertNotEqual(ran.returncode, 0)
                self.assertIn(f"arena.{name}", ran.stdout + ran.stderr)
                self.assertNotIn("shared", ran.stdout)

    def test_the_links_of_a_program_lead_to_the_library(self):
        check = "check_x() { fix_dependency arena; build_crate boxes; echo shared; }"
        ran = self.run_with(f"{check}; out=$built; in_copy x")
        self.assertEqual((ran.returncode, ran.stdout.splitlines()[:1]), (0, ["shared"]), ran.stdout + ran.stderr)

    def test_no_client_uses_a_shared_file_that_has_changed(self):
        """As if a case had written it. A client that is refused because of that isn't refused for its own edit."""
        cases = [(f'echo more >> "$out/arena.{name}"', f"its arena.{name} has changed") for name in self.OUTPUTS]
        cases += [
            ('rm "$out/arena.typing"', "its arena.typing has changed"),
            ('echo >> "$here/arena/src/lib.rt"', "its source has changed"),
            ('touch "$here/arena/src/more.rt"', "its source has changed"),
            ('cp "$built/core.contracts" "$work"; ln -sf "$work/core.contracts" "$out"', "a link to core has changed"),
            ('ln -sf "$built/core.interface" "$out/core.contracts"', "a link to core has changed"),
            ('own "$out/core.contracts"; cp "$built/core.contracts" "$out"', "a link to core has changed"),
            ('rm "$out/core.contracts.below"', "a link to core has changed"),
            ('rm "$work/first/arena.typing"; echo more >> "$out/arena.typing"', "its arena.typing has changed"),
            ('mv "$built/core.contracts" "$work"', "core.contracts has gone"),
        ]
        client = 'if build_crate boxes 2> "$work/errors"; then echo proved; else echo refused; fi'
        kept = 'mkdir "$work/kept"; cp -RP "$out" "$here" "$built" "$work/first" "$work/kept"'
        again = 'rm -r "$out" "$here" "$built" "$work/first"; cp -RP "$work"/kept/* "$work"'
        lines = [f"{again}; echo ==; ({edit}; {client}) || echo ended" for edit, _ in [(":", ""), *cases]]
        ran = self.run_with("\n".join([f"fix_dependency arena; {client}; {kept}", *lines]))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        before, unchanged, *found = ran.stdout.split("==\n")
        self.assertEqual([before, unchanged], ["proved\n", "proved\n"])
        for (edit, said), lines in zip(cases, found):
            with self.subTest(edit=edit):
                self.assertEqual(lines.splitlines()[-2:], [f"since arena was built, {said}", "ended"])
                self.assertNotRegex(lines, "(?m)^(proved|refused)$")
        self.assertEqual(len(found), len(cases))


if __name__ == "__main__":
    unittest.main()
