#!/usr/bin/env python3
"""Whether the recheck of a verdict gets every cache that the proof left, and no others."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[2] / "rattle"


def made(crate, *steps):
    return [f"{crate}/{Path(crate).name}.{step}.cache" for step in steps]


LOGIC = ["bazel/checked_linux_logic.logic"]
STD = [
    folder
    for name in ["os", "access", "global", "alloc", "heap", "std"]
    for folder in made(f"library/{name}", "contracts", "theorem")
]
CORE = made("library/core", "contracts", "theorem")


class Caches(unittest.TestCase):
    def run_with(self, program, folders, empty=()):
        """What the script lists if a build left these, and how it ends. All but `empty` have a checked module."""
        with tempfile.TemporaryDirectory() as folder:
            for name in folders:
                (Path(folder) / name / "long").mkdir(parents=True)
                (Path(folder) / name / "long" / ("other" if name in empty else "A.oantt")).touch()
            # It needs a newer bash than the one in a Mac's /bin.
            command = ["bash", RATTLE / "bootstrap/recheck/caches.sh", program]
            done = subprocess.run(command, env={**os.environ, "BIN": folder}, capture_output=True, text=True)
            listed = [str(Path(line).relative_to(Path(folder).resolve())) for line in done.stdout.splitlines()]
            return listed, done

    def listed(self, program, folders):
        listed, done = self.run_with(program, folders)
        self.assertEqual(done.returncode, 0, done.stderr)
        return listed

    def test_program_with_no_logic_of_the_compiler(self):
        folders = [*LOGIC, *CORE, *STD, *made("tests/programs/cat", "theorem", "verdict")]
        self.assertEqual(self.listed("tests/programs/cat", folders), folders)

    def test_logic_of_the_compiler_and_of_a_target(self):
        logic = [*LOGIC, "compiler/front_logic.logic", "compiler/logic.logic"]
        logic += ["targets/system/program/logic.logic", "targets/os/system/loads/logic.logic"]
        folders = [*logic, *CORE, *STD, *made("tests/programs/cat", "theorem", "verdict")]
        packages = ["compiler/logic", "targets/system/program/logic"]  # which have that name too
        self.assertEqual(self.listed("tests/programs/cat", folders + packages), folders)

    def test_library_crates_that_are_sliced_and_not(self):
        arena = made("library/arena", "contracts", "theorem", "typing")
        folders = [*LOGIC, *CORE, *arena, *STD, *made("tests/programs/boxes", "theorem", "verdict")]
        unused = made("library/core", "typing")
        self.assertEqual(self.listed("tests/programs/boxes", folders + unused), folders)

    def test_crate_that_only_another_program_of_the_file_uses(self):
        # `bits` itself uses only `core`, and `single_ones` beside it uses `std`.
        folders = [*LOGIC, *CORE, *made("tests/library/bits", "theorem", "verdict")]
        listed, done = self.run_with("tests/library/bits", folders)
        self.assertEqual((listed, done.returncode), (folders, 0), done.stderr)
        self.assertIn("note: no proof of library/std in ", done.stderr)

    def test_step_whose_folder_is_empty(self):
        """A step that took its results from another build leaves such a folder."""
        folders = [*LOGIC, *CORE, *made("tests/library/bits", "theorem", "verdict")]
        self.assertEqual(self.listed("tests/library/bits", folders), folders)
        for told in folders[1:]:
            with self.subTest(told=told):
                listed, done = self.run_with("tests/library/bits", folders, [told])
                self.assertEqual(done.returncode, 1)
                self.assertNotIn(told, listed)
                self.assertIn(" has no checked modules in ", done.stderr)

    def test_session_refuses_a_cache_without_modules(self):
        script = f". {RATTLE}/bootstrap/recheck/session.sh; root=. caches=(whole other) ANTT_CORE=none; prepare; echo passed"
        for left, status in (("other/A.oantt", 0), ("other/A.antt", 1), ("other/", 1), ("", 1)):
            with self.subTest(left=left), tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "whole").mkdir()
                (Path(folder) / "whole/A.oantt").touch()
                if left:
                    (Path(folder) / "other").mkdir()
                if not left.endswith("/") and left:
                    (Path(folder) / left).touch()
                command = ["bash", "-euo", "pipefail", "-c", script]
                done = subprocess.run(command, cwd=folder, env=dict(os.environ), capture_output=True, text=True)
                self.assertEqual(done.returncode, status, done.stderr)
                self.assertEqual("error: other has no checked modules" in done.stderr, status == 1, done.stderr)

    def test_step_that_left_no_module_files(self):
        folders = [*LOGIC, *CORE, *made("tests/library/bits", "theorem", "verdict")]
        self.assertEqual(self.listed("tests/library/bits", folders), folders)
        for told in (*CORE, *folders[-2:]):
            with self.subTest(told=told):
                listed, done = self.run_with("tests/library/bits", [*folders, f"{told}/no-module-files"], [told])
                self.assertEqual(done.returncode, 1)
                self.assertNotIn(told, listed)
                self.assertIn("left no module files", done.stderr)

    def test_whoever_else_reads_module_files_refuses_that_folder(self):
        """The recheck's session, and the two tests that read them. Each takes a folder with a module's file and no mark."""
        variants = (RATTLE / "tests/programs/variants.sh").read_text(encoding="utf-8")
        loop = variants.partition("    for step in contracts theorem; do\n        [[ -d $out/")
        loop = "".join(loop[1:]).partition("\n    done\n")
        readers = {
            "the session": f". {RATTLE}/bootstrap/recheck/session.sh; root=. caches=(a.theorem.cache) ANTT_CORE=none; prepare",
            "names_test": f"exec bash {RATTLE}/tests/verdict/names.sh",
            "variants_test": "out=. crate=a; mkdir -p a.contracts.cache; touch a.contracts.cache/A.oantt; " + "".join(loop[:2]),
        }
        for reader, script in readers.items():
            for file, word in (("no-module-files", "left no module files|to leave no module files"), ("A.oantt", None)):
                with self.subTest(reader=reader, file=file), tempfile.TemporaryDirectory() as folder:
                    cache = Path(folder) / "a.theorem.cache"
                    cache.mkdir()
                    (cache / "A.oantt").write_text("--@ items 1\n", encoding="utf-8")
                    (cache / file).touch()
                    command = ["bash", "-euo", "pipefail", "-c", script]
                    env = {**os.environ, "TEST_TMPDIR": folder}
                    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True)
                    said = done.stdout + done.stderr
                    if word:
                        self.assertEqual(done.returncode, 1, said)
                        self.assertRegex(said, word)
                    else:  # so the mark alone is what each refuses
                        self.assertNotIn("module files", said)
                        self.assertTrue(done.returncode == 0 or "this needs two crates with machine code" in said, said)

    def test_proof_that_is_missing(self):
        arena = made("library/arena", "contracts", "theorem", "typing")
        program = made("tests/programs/boxes", "theorem", "verdict")
        folders = [*LOGIC, *CORE, *arena, *STD, *program]
        for crate, step in [
            ("library/std", "theorem"),
            ("library/arena", "typing"),
            ("library/core", "contracts"),
            ("tests/programs/boxes", "verdict"),
        ]:
            with self.subTest(crate=crate, step=step):
                left = [it for it in folders if it not in made(crate, step)]
                _, done = self.run_with("tests/programs/boxes", left)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(f"error: no {step} of {crate} in ", done.stderr)


class Readers(unittest.TestCase):
    def test_each_names_the_folder_of_a_checked_logic_with_its_ending(self):
        """That of //A/B:NAME is A/B/NAME.logic. A test of the verdict once still read A/B/NAME. Only a full run would show that."""
        shown = subprocess.check_output(["git", "ls-files", "-z", ":/*BUILD.bazel", ":/*.sh", ":/*.py", ":/*.yml"], cwd=RATTLE)
        texts = {Path(it): (RATTLE / it).read_text(encoding="utf-8") for it in shown.decode().split("\0") if it}
        rule = re.compile(r'^(?:rattle|checked)_logic\(\n    name = "(\w+)"', re.MULTILINE)
        names = {name for text in texts.values() for name in rule.findall(text)}
        self.assertLessEqual({"checked_logic", "front_logic", "logic", "with_x86"}, names)
        old = re.compile(rf"""(?:\bbin["}}]*|\.\.)/(?:[\w.*-]+/)*(?:{"|".join(sorted(names))})(?![\w./-])""")
        once = 'cp -rL "$work"/other/bazel-out/*/bin/tests/axioms/logic "$work"', "rm -r ../logic && cp -r stale ../logic"
        self.assertTrue(all(map(old.search, once)))
        found = [f"{it}: {line}" for it, text in texts.items() for line in text.splitlines() if old.search(line)]
        self.assertEqual([it for it in found if Path(__file__).name not in it], [])


if __name__ == "__main__":
    unittest.main()
