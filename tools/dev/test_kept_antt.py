"""kept_antt.py with a Bazel that writes a few small files."""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.append(str(CI))
import earlier  # noqa: E402
import kept_antt  # noqa: E402

BIN, HOST = "k8-fastbuild/bin/external", "k8-opt-exec/bin/external"
PROGRAM = f"{BIN}/+antt_src+antt_src/antt"
LIBRARY = f"{BIN}/+antt_src+antt_src/libantt_elab.rlib"
STAMP = f"{HOST}/+antt_src+antt_src/build.out_dir/a/stamp"
OBJECT = f"{BIN}/rules_rust+/ffi/cc/allocator_library.o"
EMPTY = f"{BIN}/serde/build.out_dir"  # most scripts write nothing into the folder that they get
BUILT = {PROGRAM: b"program", LIBRARY: b"library", STAMP: b"stamp", OBJECT: b"object"}
FAKE = """#!/bin/bash
# It has an output base in $BASE, and says what it was asked in $BASE.asked.
echo "$1" >> "$BASE.asked"
case $1 in
  info) mkdir -p "$BASE" && echo "$BASE" ;;
  aquery) cat "$BASE.graph" ;;
  query) [[ $* != *//no:such* ]] || exit 7; [[ $* != *"set(//antt:std"* ]] || echo @antt_src//:antt ;;
  shutdown) ;;
  build)
    [ ! -e "$BASE.broken" ] || exit 1
    mkdir -p "$BASE/execroot/_main" "$BASE/action_cache"
    cp -R "$BASE.source/." "$BASE/execroot/_main/bazel-out"
    for name in action_cache filename_index timestamp; do echo "$name" > "$BASE/action_cache/$name.blaze"; done ;;
  *) exit 2 ;;
esac
"""


def graph():
    """What aquery says of a crate, a script that runs while it is built, and of a step that isn't kept."""
    parts, ids = [], {}

    def part(path):
        parent, _, label = path.rpartition("/")
        above = {"parentId": part(parent)} if parent else {}
        if path not in ids:
            ids[path] = len(ids) + 1
            parts.append({"id": ids[path], "label": label, **above})
        return ids[path]

    steps = [
        ("Rustc", [PROGRAM]),
        ("Rustc", [LIBRARY]),
        ("CargoBuildScriptRun", [STAMP.rpartition("/a/")[0]]),
        ("CargoBuildScriptRun", [EMPTY]),
        ("CppCompile", [OBJECT, OBJECT + ".d"]),  # Bazel may keep the second in its memory
        ("FileWrite", [f"{BIN}/+antt_src+antt_src/params"]),
    ]
    artifacts, actions = [], []
    for mnemonic, outputs in steps:
        numbers = []
        for path in outputs:
            artifacts.append({"id": len(artifacts) + 1, "pathFragmentId": part(f"bazel-out/{path}")})
            numbers.append(len(artifacts))
        actions.append({"mnemonic": mnemonic, "outputIds": numbers})
    return json.dumps({"artifacts": artifacts, "actions": actions, "pathFragments": parts})


class KeptAntt(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        (self.root / "bin").mkdir()
        (self.root / "bin/bazelisk").write_text(FAKE)
        (self.root / "bin/bazelisk").chmod(0o755)
        for value in (
            mock.patch.object(kept_antt, "system", lambda: "a linker"),
            mock.patch.object(kept_antt, "name", lambda: "antt-key"),
        ):
            value.start()
            self.addCleanup(value.stop)

    def job(self, name, action, files="", built=BUILT, broken=False, **settings):
        """Runs an action in the checkout of a job. Gives what it printed, its outputs, and whether it failed."""
        rattle, base = self.root / name / "rattle", self.root / name / "base"
        source = Path(f"{base}.source")
        (rattle / "build").mkdir(parents=True, exist_ok=True)
        (source / EMPTY).mkdir(parents=True, exist_ok=True)
        for path, content in built.items():
            (source / path).parent.mkdir(parents=True, exist_ok=True)
            (source / path).write_bytes(content)
        Path(f"{base}.graph").write_text(graph())
        if broken:
            Path(f"{base}.broken").touch()
        with contextlib.suppress(FileExistsError):
            (rattle / "bazel-out").symlink_to(base / kept_antt.OUTPUTS)
        said, output, failed = io.StringIO(), self.root / name / "output", None
        output.unlink(missing_ok=True)
        settings |= {
            "PATH": f"{self.root}/bin:{os.environ['PATH']}",
            "BASE": str(base),
            "FILES": files,
            "GITHUB_OUTPUT": str(output),
        }
        with (
            mock.patch.object(kept_antt, "RATTLE", rattle),
            mock.patch.dict(os.environ, settings),
            contextlib.redirect_stdout(said),
        ):
            os.environ.pop("GITHUB_STEP_SUMMARY", None)
            try:
                getattr(kept_antt, action)()
            except (SystemExit, subprocess.CalledProcessError) as error:
                failed = str(error)
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines()) if output.exists() else {}
        return said.getvalue(), outputs, failed

    def asked(self, name):
        return Path(f"{self.root / name}/base.asked").read_text().split()

    def made(self):
        """One job's archive, and the hash that it hands on."""
        _, outputs, failed = self.job("maker", "make")
        self.assertIsNone(failed)
        self.assertEqual(outputs["name"], "antt-key")
        return self.root / "maker/rattle/build/kept-antt", outputs["files"]

    def give(self, name, folder, change=lambda folder: None):
        target = self.root / name / "rattle/build/kept-antt"
        target.mkdir(parents=True)
        for file in folder.iterdir():
            (target / file.name).write_bytes(file.read_bytes())
        change(target)

    def tree(self, name):
        root = self.root / name / "base" / kept_antt.OUTPUTS
        return {str(it.relative_to(root)): it.read_bytes() for it in root.rglob("*") if it.is_file()}

    def test_a_job_takes_the_files_and_bazels_record_of_them(self):
        folder, files = self.made()
        self.assertEqual(sorted(it.name for it in folder.iterdir()), ["antt.tar", "files"])
        with tarfile.open(folder / "antt.tar") as archive:
            self.assertEqual({*archive.getnames()}, kept_antt.RECORDS | {f"{kept_antt.OUTPUTS}/{path}" for path in BUILT})
        self.assertLess(self.asked("maker").index("aquery"), self.asked("maker").index("shutdown"))  # or it starts another server
        self.give("part", folder)
        said, _, failed = self.job("part", "take", files)
        self.assertIsNone(failed)
        self.assertIn("in 4 files", said)
        self.assertEqual(self.tree("part"), BUILT)
        self.assertEqual([*(self.root / "part/base" / kept_antt.OUTPUTS / EMPTY).iterdir()], [])
        self.assertEqual(
            {it.name for it in (self.root / "part/base/action_cache").iterdir()}, {Path(it).name for it in kept_antt.RECORDS}
        )
        self.assertNotIn("build", self.asked("part"))
        self.assertFalse((self.root / "part/rattle/build/kept-antt").exists())  # Bazel would look for packages there
        self.assertEqual([it.name for it in (self.root / "part/base").iterdir() if it.name.startswith("tmp")], [])
        said, _, failed = self.job("part", "compare", files)
        self.assertIsNone(failed)
        self.assertIn("the same bytes in all 4 files", said)

    def test_a_damaged_or_foreign_archive_is_refused_and_antt_compiled(self):
        folder, files = self.made()

        def again(change):
            """Packs the same members after a change."""

            def replace(folder):
                with tarfile.open(folder / "antt.tar") as archive:
                    members = [(it, archive.extractfile(it).read()) for it in archive]
                with tarfile.open(folder / "antt.tar", "w") as archive:
                    for member, content in change(members):
                        member.size = len(content)
                        archive.addfile(member, io.BytesIO(content))

            return replace

        def other(path, content):
            return again(lambda members: [(it, content if it.name.endswith(path) else data) for it, data in members])

        def more(name, **values):
            member = tarfile.TarInfo(name)
            for key, value in values.items():
                setattr(member, key, value)
            return again(lambda members: [*members, (member, b"")])

        def kind(path, kind):
            def change(members):
                for member, _ in members:
                    if member.name.endswith(path):
                        member.type, member.linkname = kind, "/x"
                return [(it, b"" if it.name.endswith(path) else data) for it, data in members]

            return again(change)

        def longer_list(folder):
            path = f"{BIN}/+other/x"
            text = (folder / "files").read_text() + f"{hashlib.sha256(b'').hexdigest()}  {path}\n"
            (folder / "files").write_text(text)
            more(f"{kept_antt.OUTPUTS}/{path}")(folder)

        cases = {
            "nothing": lambda folder: [it.unlink() for it in folder.iterdir()],
            "no archive": lambda folder: (folder / "antt.tar").unlink(),
            "half of it": lambda folder: os.truncate(folder / "antt.tar", 5000),
            "a library with one other byte": other(LIBRARY, b"librarx"),
            "a file less": again(lambda members: [it for it in members if not it[0].name.endswith(LIBRARY)]),
            "no record": again(lambda members: [it for it in members if "action_cache.blaze" not in it[0].name]),
            "a proof beside them": more(f"{kept_antt.OUTPUTS}/k8-fastbuild/bin/library/core/core.theorem"),
            "a file elsewhere": more("../../x"),
            "a name that would be a command of GitHub's": more("x\n::error::x"),
            "a folder in place of a file": kind(LIBRARY, tarfile.DIRTYPE),
            "a link in place of a file": kind(LIBRARY, tarfile.SYMTYPE),
            "a longer list with its file": longer_list,
            "another list": lambda folder: (folder / "files").write_text("x"),
        }
        for number, (case, change) in enumerate(cases.items()):
            with self.subTest(case):
                name = f"part-{number}"
                self.give(name, folder, change)
                said, _, failed = self.job(name, "take", files)
                self.assertIsNone(failed)
                self.assertIn("This job compiles AnTT itself", said)
                self.assertNotIn("\n::", said)
                self.assertIn("the same bytes in all 4 files", said)
                self.assertEqual(self.asked(name).count("build"), 1)
                self.assertEqual(self.tree(name), BUILT)
        self.assertEqual([*self.root.rglob("x")], [])

    def test_what_a_job_compiles_in_place_of_a_damaged_one_has_to_match_too(self):
        folder, files = self.made()
        self.give("part", folder, lambda folder: (folder / "antt.tar").unlink())
        _, _, failed = self.job("part", "take", files, built=BUILT | {LIBRARY: b"another"})
        self.assertIn("the tests ran with another AnTT", failed)
        self.give("broken", folder, lambda folder: (folder / "antt.tar").unlink())
        self.assertIsNotNone(self.job("broken", "take", files, broken=True)[2])

    def test_a_job_that_has_built_something_leaves_its_files(self):
        folder, files = self.made()
        self.give("other", folder)
        own = self.root / "other/base" / kept_antt.OUTPUTS / "own"
        for file in (own, self.root / "other/base/action_cache/own"):
            file.parent.mkdir(parents=True)
            file.write_text("own")
        said, _, _ = self.job("other", "take", files)
        self.assertIn("Bazel has built something here already", said)
        self.assertEqual(own.read_text(), "own")
        self.assertEqual((self.root / "other/base/action_cache/own").read_text(), "own")

    def test_without_a_name_each_job_compiles_its_own(self):
        self.assertIn("No job handed AnTT over", self.job("part", "take")[0])
        self.assertFalse((self.root / "part/base.asked").exists())

    def test_nothing_to_compare_with_is_no_comparison(self):
        self.job("mac", "make")
        said, _, failed = self.job("mac", "compare")
        self.assertIn("no job made a list of AnTT's files to compare these with", failed)
        self.assertIn(f"{hashlib.sha256(b'library').hexdigest()}  {LIBRARY}", said)  # to see what this one gave

    def test_after_a_failed_upload_each_job_compiles_its_own_and_compares(self):
        _, files = self.made()
        said, _, failed = self.job("part", "take", files)
        self.assertIsNone(failed)
        self.assertIn("This job compiles AnTT itself", said)
        self.assertIn("the same bytes in all 4 files", said)
        self.assertEqual(self.tree("part"), BUILT)
        self.assertIn("the tests ran with another AnTT", self.job("other", "take", files, built=BUILT | {LIBRARY: b"another"})[2])

    def test_the_comparison_covers_every_file(self):
        _, files = self.made()
        self.assertIsNone(self.job("same", "make")[2] or self.job("same", "compare", files)[2])
        for number, path in enumerate(BUILT):
            built = BUILT | {path: b"other"}
            self.job(f"other-{number}", "make", built=built)
            self.assertIn("another AnTT", self.job(f"other-{number}", "compare", files, built=built)[2])
        self.assertEqual(number, 3)
        more = BUILT | {STAMP + ".2": b""}  # a script wrote one more file into its folder
        self.job("more", "make", built=more)
        self.assertIn("another AnTT", self.job("more", "compare", files, built=more)[2])

    def test_a_link_among_the_outputs_is_not_kept(self):
        source = self.root / "maker/base.source" / STAMP
        source.parent.mkdir(parents=True)
        (source.parent / "link").symlink_to("/etc/hosts")
        with self.assertRaisesRegex(ValueError, "is a link"):
            self.job("maker", "make")

    def test_a_trial_compiles_it_only_for_targets_that_need_it(self):
        for targets, kept in (
            ("//library/core", False),
            ("//antt:std", True),
            ("--define=checked=off //antt:std", True),
            ("//no:such", False),  # the tests say so
            ("", True),
        ):
            with self.subTest(targets):
                name = f"trial-{len(targets)}"
                said, outputs, failed = self.job(name, "make", TARGETS=targets)
                self.assertEqual((bool(outputs), failed), (kept, None), said)

    def test_only_a_whole_one_is_taken_from_an_earlier_run(self):
        folder, files = self.made()

        def found(name, change=lambda folder: None, repository=1, digest=None):
            self.give("kept-" + name, folder, change)
            with io.BytesIO() as packed:
                with zipfile.ZipFile(packed, "w") as file:
                    for it in sorted((self.root / f"kept-{name}/rattle/build/kept-antt").iterdir()):
                        file.write(it, it.name)
                content = packed.getvalue()
            run = {"id": 7, "head_repository_id": repository, "repository_id": 1}
            artifact = {"id": 1, "expired": False, "workflow_run": run}
            artifact["digest"] = digest or f"sha256:{hashlib.sha256(content).hexdigest()}"
            listing = json.dumps({"artifacts": [artifact]}).encode()
            with mock.patch.object(earlier, "get", lambda path: content if path.endswith("/zip") else listing):
                said, outputs, failed = self.job(name, "find")
            self.assertIsNone(failed)
            self.assertEqual((self.root / name / "rattle/build/kept-antt").exists(), bool(outputs), said)
            return outputs

        self.assertEqual(found("whole"), {"name": "antt-key", "key": "key", "files": files})
        self.assertEqual(found("damaged", lambda folder: os.truncate(folder / "antt.tar", 5000)), {})
        self.assertEqual(found("program", lambda folder: (folder / "files").unlink()), {})
        self.assertEqual(found("outside", repository=2), {})
        self.assertEqual(found("digest", digest="sha256:0"), {})

    def test_a_large_machine_gets_only_the_program(self):
        folder, files = self.made()
        self.give("large", folder)
        named = f"{hashlib.sha256(b'program').hexdigest()}  antt"
        self.assertEqual(self.job("large", "program", files)[1:], ({"program": named}, None))
        build = self.root / "large/rattle/build"
        self.assertEqual({it.name: it.read_bytes() for it in build.iterdir()}, {"antt": b"program"})
        # A machine that compiles its own goes on, but its Bazel gets none that another job would compare.
        for name, change, listed in (
            ("damaged", lambda folder: os.truncate(folder / "antt.tar", 5000), files),
            ("another", lambda folder: None, "0" * 64),
            ("gone", lambda folder: (folder / "antt.tar").unlink(), files),
            ("unlisted", lambda folder: None, ""),
        ):
            self.give(name, folder, change)
            said, outputs, failed = self.job(name, "program", listed)
            self.assertIn("compiles AnTT itself", said)
            self.assertEqual((outputs, failed), ({}, None))
            self.assertEqual([*(self.root / name / "rattle/build").iterdir()], [])
        self.assertEqual(self.job("none", "program", files)[1:], ({}, None))

    def test_bazel_takes_only_the_program_that_the_first_job_named(self):
        right, other = (f"{hashlib.sha256(text).hexdigest()}  antt" for text in (b"program", b"other"))
        whole = f"{'0' * 64}  the compiler for x86-64\n{right}\n{'0' * 64}  rattle"  # as the native workflows say it
        for number, (content, sums, taken) in enumerate(
            (
                (b"program", right, True),
                (b"program", whole, True),
                (b"program", other, False),
                (b"other", whole, False),
                (b"", right, False),
                (None, whole, False),
                (None, "", False),
                (b"program", "", False),
                (b"program", None, False),
                (b"program", right.replace("antt", "rattle"), False),
                (b"program", f"{right}\n{other}", False),
            )
        ):
            root = self.root / f"use-{number}"
            for folder in ("tools/ci", "rattle/build"):
                (root / folder).mkdir(parents=True)
            script = shutil.copy(CI / "use-antt", root / "tools/ci")
            if content is not None:
                (root / "rattle/build/antt").write_bytes(content)
            settings = {name: value for name, value in os.environ.items() if name != "SUMS"}
            settings |= {} if sums is None else {"SUMS": sums}
            done = subprocess.run([script], env=settings, capture_output=True, text=True)
            self.assertEqual(done.returncode == 0, taken, (content, sums, done))
            option = root / "rattle/user.bazelrc"
            self.assertEqual(option.read_text() if option.exists() else "", "build --//bazel:antt=//:build/antt\n" * taken)

    def test_each_job_that_takes_the_program_knows_which(self):
        workflows, found = CI.parents[1] / ".github/workflows", []
        for file in sorted(workflows.glob("*.yml")):
            for job in re.split(r"(?m)^(?=  [\w-]+:\n)", file.read_text(encoding="utf-8"))[1:]:
                head, *steps = re.split(r"(?m)^      - ", job)
                for number, step in enumerate(steps):
                    if "tools/ci/use-antt" in step:
                        settings = re.findall(r"(?m)^ +SUMS: (.*)$", head) + re.findall(r"(?m)^ +SUMS: (.*)$", step)
                        found.append((file.name, job.partition(":")[0].strip(), *settings))
                        self.assertNotIn("continue-on-error", step)
                        if file.name == "tests.yml":  # It has to take it whenever the step before has it.
                            self.assertIn("\n        if: ${{ steps.antt.outputs.program }}\n", step)
                            self.assertRegex(
                                steps[number - 1], r"\n        id: antt\n(.*\n)*.* tools/ci/kept_antt\.py program( |$)"
                            )
                        else:
                            self.assertNotIn("\n        if:", step)
        sums = "${{ needs.compiler.outputs.sums }}"
        mac = [("macos.yml", job, sums) for job in ("whole", "foreign", "threads", "prove", "verdict", "verdicts")]
        large = ("tests.yml", "test", "${{ steps.antt.outputs.program }}")
        self.assertEqual(found, [("arm64-linux.yml", "verdicts", sums), *mac, large])

    def test_the_name_has_all_that_the_files_depend_on(self):
        mock.patch.stopall()
        names = set()
        for inputs, linker in (("a", "x"), ("b", "x"), ("a", "y")):
            with (
                mock.patch.object(kept_antt, "asked", lambda *words, inputs=inputs: inputs),
                mock.patch.object(kept_antt, "system", lambda linker=linker: linker),
            ):
                names.add(kept_antt.name())
        self.assertEqual(len(names), 3)
        # Two workflows write the first part of their own machine's name out.
        for machine, system in (("aarch64", "linux"), ("arm64", "darwin")):
            with (
                mock.patch.object(kept_antt, "asked", lambda *words: ""),
                mock.patch.object(kept_antt, "system", lambda: ""),
                mock.patch.object(kept_antt.platform, "machine", lambda machine=machine: machine),
                mock.patch.object(kept_antt.sys, "platform", system),
            ):
                self.assertRegex(kept_antt.name(), f"^antt-{machine}-{system}-[0-9a-f]{{16}}$")


if __name__ == "__main__":
    unittest.main()
