#!/usr/bin/env python3
"""tools/ci/twins.py, with files that a test writes in place of Bazel."""

import contextlib
import fnmatch
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import tests
import twins

ROOT = Path(__file__).resolve().parents[2]
LEVELS = {"sort": [".baseline"], "words": [".baseline"], "cat": [".baseline", ".o3", ".o3_crates"]}
# What `run` calls, directly or not, in the files whose functions MODE names, and what can't mix up two executables.
APART = {
    "main.rt": {"asks_for", "print", "version"},  # only for `--help` and `--version`
    "proofs.rt": {
        *("check_output", "conditional_verdict", "contracts", "logic", "theorem", "typing"),  # other steps, which refuse `--each`
        *("note_limits", "note_loads", "note_processor", "note_space", "note_target"),  # about the one program
        *("read_theorems", "start", "without_sources"),
    },
    "arguments.rt": {"level", "may_read", "parse", "wants_notes"},  # one executable's own, as in a step of its own
    "disk.rt": {"cannot", "damaged", "note", "read", "write"},  # one file's bytes, or a message
}
OPTIONS = ["--jobs=HOST_CPUS*2", "--define=begun=/begun", "--define=twins=together", "--define=checked=run"]


class Built:
    """A folder like bazel-bin, first as one shared step for each program leaves it, and then as separate steps do."""

    def __init__(self, folder, shared=lambda files: files, separate=True, own=(), listed=tuple(LEVELS), unasked=()):
        self.folder, self.separate, self.listed = Path(folder, "bin"), separate, listed
        self.folder.mkdir()
        targets = [f"//tests/{name}:{name}{level}" for name in listed for level in ["", *LEVELS[name]]]
        Path(folder, "targets").write_text("\n".join(it for it in targets if it not in unasked))
        for name, levels in LEVELS.items():
            package = self.folder / "tests" / name
            files = shared({name + level: f"{name}{level}" for level in ["", *levels]})
            if not files:
                continue
            (package / f"{name}.verdict.cache").mkdir(parents=True)
            (package / f"{name}_test.runfiles").mkdir()
            (package / f"{name}_test.runfiles" / f"{name}.verdict").write_text("a copy, and no step's own output")
            for file in [name + level for level in ["", *levels]]:
                (package / f"{file}.verdict").write_text("what the step wrote")
            for file, text in files.items():
                (package / file).write_text(text)
                if file in own:
                    (package / f"{file}.verdict.cache").mkdir()

    def query(self, expression, *_):
        rows = [
            (f"//tests/{name}:{name}", {"name": "twins", "stringDictValue": [{"key": name + it} for it in LEVELS[name]]})
            for name in self.listed
        ]
        return [json.dumps({"rule": {"name": name, "attribute": [row]}}) for name, row in rows]

    def bazel(self, *words):
        if words[0] == "info":
            return f"{self.folder}\n"
        assert "--define=twins=apart" in words
        for label in Path(words[-1].partition("=")[2]).read_text().splitlines():
            package, name = label.removeprefix("//").split(":")
            (self.folder / package / name).write_text(name)
            if self.separate:
                (self.folder / package / f"{name}.verdict.cache").mkdir(exist_ok=True)
        return ""


class Twins(unittest.TestCase):
    def ran(self, count="all", options=OPTIONS, **how):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            built = Built(folder, **how)
            Path(folder, "options").write_text("\n".join(options))
            with (
                mock.patch.object(twins, "bazel", side_effect=built.bazel) as self.asked,
                mock.patch.object(tests, "query", side_effect=built.query) as self.queried,
                mock.patch.object(twins, "KEPT", Path(folder, "kept")),
                contextlib.chdir(folder),
            ):
                return twins.main(count), said.getvalue()

    def test_the_same_files_pass_and_are_counted(self):
        self.assertEqual(self.ran()[0], 0)
        self.assertIn("Compared 8 executables of 3 of the 3 programs with variants here\n0 of these", self.ran()[1])

    def test_two_swapped_executables_are_seen(self):
        def swapped(files):
            first, second, *others = files
            return {first: files[second], second: files[first], **{it: files[it] for it in others}}

        wrong = self.ran(shared=swapped)[0]
        self.assertIn("tests/sort/sort differs", wrong)
        self.assertIn("tests/sort/sort.baseline differs", wrong)

    def test_one_level_written_twice_is_seen(self):
        def twice(files):
            return {**files, "cat.o3_crates": files["cat.o3"]} if "cat.o3" in files else files

        self.assertIn("tests/cat/cat.o3_crates differs", self.ran(shared=twice)[0])

    def test_a_program_whose_files_are_all_one_shows_nothing(self):
        self.assertIn("would show nothing", self.ran(shared=lambda files: dict.fromkeys(files, "same"))[0])
        self.assertIn("would show nothing", self.ran("1", shared=lambda files: dict.fromkeys(files, "same"))[0])

    def test_a_sample_of_one_keeps_the_bad_pair_and_adds_a_control(self):
        def shared(files):
            return files if "cat" in files else dict.fromkeys(files, "same")

        with mock.patch.object(twins, "chosen", lambda found, commit, every: [*found] if every == 1 else ["//tests/sort:sort"]):
            result, said = self.ran("20", shared=shared)
        self.assertIn(".baseline differs", result)
        self.assertIn("Compared 6 executables of 2 of the 3 programs with variants here\n1 of these have all alike", said)
        self.assertIn("//tests/cat:cat", said)

    def test_a_program_with_one_file_here_hides_no_fault_of_the_others(self):
        """It has no two that could be the same, so a sample of it alone would pass."""

        def shared(files):
            return {"cat": "cat"} if "cat" in files else dict.fromkeys(files, "same")

        with mock.patch.object(twins, "chosen", lambda found, commit, every: [*found] if every == 1 else ["//tests/cat:cat"]):
            result = self.ran("20", shared=shared, unasked=[f"//tests/cat:cat{level}" for level in LEVELS["cat"]])[0]
        self.assertIn("would show nothing", result)

    def test_another_level_still_shows_a_difference_when_two_are_alike(self):
        def twice(files):
            first, second, *others = files
            return {first: files[first], second: files[first], **{it: files[it] for it in others}}

        self.assertIn("tests/cat/cat.baseline differs", self.ran(shared=twice)[0])

    def test_a_file_at_the_top_of_the_workspace_has_a_label(self):
        self.assertEqual(twins.target(Path("cat.o3")), "//:cat.o3")
        self.assertEqual(twins.target(Path("tests/cat/cat.o3")), "//tests/cat:cat.o3")

    def test_it_fails_if_the_second_build_had_no_step_for_each(self):
        self.assertIn("sort.baseline had no step of its own", self.ran(separate=False)[0])

    def test_it_fails_if_the_targets_have_such_programs_and_none_is_there(self):
        for count in ("all", "20"):
            wrong = self.ran(count, shared=lambda files: {})[0]
            self.assertEqual(len(re.findall("isn't there, and tests.py was to build it", wrong)), 8)

    def test_it_fails_if_the_sample_is_empty(self):
        with mock.patch.object(twins, "chosen", return_value=[]):
            self.assertIn("compared 0 executables", self.ran("20")[0])
        self.assertEqual(self.asked.call_count, 1)  # it built nothing again

    def test_a_part_without_such_programs_says_so(self):
        result, said = self.ran("20", shared=lambda files: {}, listed=())
        self.assertEqual(result, 0)
        self.assertIn("Compared none: Bazel lists no program with variants for these targets", said)

    def test_it_fails_if_a_step_wrote_for_another_program_and_bazel_lists_none(self):
        """So a rule's new name for its variants can't leave the comparison with nothing to do."""
        for listed, unknown in (((), 5), (("cat",), 2)):
            wrong = self.ran("20", listed=listed)[0].splitlines()[1:]
            self.assertEqual(len(wrong), unknown)
            self.assertIn("tests/sort/sort.baseline is from another program's step, and Bazel lists none for it", wrong)

    def test_it_fails_if_a_variant_or_its_program_is_missing(self):
        for gone in ("cat.o3", "cat"):
            wrong = self.ran(count="2", shared=lambda files, gone=gone: {it: files[it] for it in files if it != gone})[0]
            self.assertEqual(wrong.splitlines()[1:], [f"tests/cat/{gone} isn't there, and tests.py was to build it"])

    def test_what_a_test_needs_of_a_program_in_another_part_is_compared_alone(self):
        others = [f"//tests/cat:cat{level}" for level in ("", ".baseline", ".o3")]

        def one(files, text="cat.o3_crates"):
            return {"cat.o3_crates": text} if "cat" in files else files

        self.assertEqual(self.ran(shared=one, unasked=others)[0], 0)
        self.assertIn("Compared 5 executables of 3 of the 3", self.ran(shared=one, unasked=others)[1])
        wrong = self.ran(shared=lambda files: one(files, "cat.o3"), unasked=others)[0]
        self.assertIn("tests/cat/cat.o3_crates differs", wrong)

    def test_a_part_may_have_only_one_file_of_its_only_such_program(self):
        """Then there are no two that could be the same, and nothing is wrong. The file itself is compared all the same."""
        others = [f"//tests/cat:cat{level}" for level in ("", ".baseline", ".o3")]
        for count in ("all", "20"):
            for text, wrong in (("cat.o3_crates", []), ("cat.o3", ["tests/cat/cat.o3_crates differs"])):

                def one(files, text=text):
                    return {"cat.o3_crates": text} if "cat" in files else {}

                result, said = self.ran(count, shared=one, listed=("cat",), unasked=others)
                self.assertEqual(result.splitlines()[1:] if result else [], wrong)
                self.assertIn("Compared 1 executables of 1 of the 1 programs with variants here\n0 of these have all alike", said)

    def test_a_part_that_needs_no_file_of_such_a_program_says_so(self):
        every = [f"//tests/{name}:{name}{level}" for name, levels in LEVELS.items() for level in ("", *levels)]
        result, said = self.ran(shared=lambda files: {}, unasked=every)
        self.assertEqual(result, 0)
        self.assertIn("Compared none: Bazel lists 3 programs with variants for these targets, but none was to be built", said)

    def test_it_fails_if_the_first_build_had_a_step_for_each(self):
        self.assertIn("sort.baseline had a step of its own", self.ran(own=["sort.baseline"])[0])

    def test_the_second_build_has_the_options_of_the_first(self):
        """Without one of them, Bazel would prove the programs again."""
        self.ran()
        for call in self.asked.call_args_list:
            self.assertEqual([it for it in call.args if it in OPTIONS], OPTIONS)
        words = self.asked.call_args.args
        self.assertGreater(words.index("--define=twins=apart"), max(map(words.index, OPTIONS)))  # as the last one counts
        self.assertIn("deps(set(//tests/sort:sort //tests/sort:sort.baseline ", self.queried.call_args.args[0])

    def test_it_fails_after_a_build_with_a_step_for_each(self):
        self.assertIn("error: this is about a build with", self.ran(options=["--define=checked=run"])[0])

    def test_the_commit_chooses_and_each_kind_has_its_share(self):
        found = {f"//tests/{number}:p": ["p", "p.baseline"] + ["p.o3"] * (number % 4 == 0) for number in range(164)}
        first, again, other = (twins.chosen(found, commit, 20) for commit in ("a", "a", "b"))
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)
        self.assertEqual(sorted(len(found[it]) for it in first), [2] * 7 + [3] * 3)  # of 123 and of 41
        times = dict.fromkeys(found, 0)
        for number in range(400):
            for label in twins.chosen(found, f"commit {number}", 20):
                times[label] += 1
        self.assertGreater(min(times.values()), 5)  # and 20 or more on average
        few = {"//:cat": ["cat", "cat.o3", "cat.dev"], "//:words": ["words", "words.o3"]}
        self.assertEqual(twins.chosen(few, "a", 20), [*few])

    def test_what_isnt_a_number_or_all_is_refused(self):
        for word in ("0", "-1", "some", ""):
            self.assertEqual(twins.main(word), twins.__doc__)


class Mode(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name, "here")
        for file in twins.MODE:
            (self.root / file).parent.mkdir(parents=True, exist_ok=True)
            (self.root / file).write_text((ROOT / file).read_text())
        self.git("init", "--quiet", "--initial-branch=main", ".")
        self.commit()
        subprocess.run(["git", "clone", "--quiet", "--bare", self.root, Path(folder.name, "main")], check=True)
        self.git("remote", "add", "origin", Path(folder.name, "main").as_uri())

    def git(self, *words):
        who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
        subprocess.run(["git", *who, *words], cwd=self.root, check=True, stdout=subprocess.DEVNULL)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "--quiet", "--allow-empty", "--message=a")

    def size(self):
        output = self.root.parent / "output"
        output.write_text("")
        with (
            mock.patch.object(twins, "ROOT", self.root),
            mock.patch.dict(os.environ, GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=""),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            twins.main("size")
        return output.read_text(), said.getvalue()

    def edited(self, file, old, new):
        path = self.root / file
        text = path.read_text()
        self.assertEqual(text.count(old), 1)
        path.write_text(text.replace(old, new))
        self.commit()
        found = self.size()
        path.write_text(text)
        self.commit()
        return found

    def test_a_branch_that_leaves_the_mode_alone_takes_a_sample(self):
        self.assertEqual(self.size(), (f"twins={twins.SAMPLE}\n", ""))
        file = "rattle/compiler/cli/rattle/src/proofs.rt"
        self.assertEqual(self.edited(file, "pub fn typing(", "pub fn types(")[0], f"twins={twins.SAMPLE}\n")

    def test_a_branch_that_changes_the_mode_compares_all(self):
        cli = "rattle/compiler/cli"
        for file, old, new, named in (
            ("rattle/bazel/proofs.bzl", "    if twins:\n", "    if twins and True:\n", "rattle/bazel/proofs.bzl"),
            (f"{cli}/rattle/src/proofs.rt", 'times.took("verdict.write");\n', "", "`verdict` in"),
            (f"{cli}/src/arguments.rt", "all.push(shared.clone());", "all.push(Vec::new());", "`words_of_each` in"),
            (
                f"{cli}/src/disk.rt",
                "let partial = numbered_path(path, number);",
                "let partial = numbered_path(path, 0);",
                "`begin_numbered` in",
            ),
            (f"{cli}/src/disk.rt", 'format!("{path}.{number}.partial")', 'format!("{path}.partial")', "`numbered_path` in"),
            (
                f"{cli}/rattle/src/proofs.rt",
                "disk::axioms_beside(it.output), list",
                "disk::axioms_beside(all[0].output), list",
                "`list_axioms` in",
            ),
            (f"{cli}/rattle/src/proved.rt", "for (arguments, bytes) in &built", "for (arguments, bytes) in built", "proved.rt"),
        ):
            output, said = self.edited(file, old, new)
            self.assertEqual(output, "twins=all\n")
            self.assertIn(named, said)

    def test_it_compares_all_if_nobody_can_say_what_changed(self):
        file = "rattle/compiler/cli/rattle/src/proofs.rt"
        self.assertEqual(self.edited(file, "pub fn verdict(", "pub fn verdicts(")[0], "twins=all\n")
        for lost in (lambda: self.git("rm", "--quiet", file), lambda: self.git("remote", "set-url", "origin", "/nowhere")):
            lost()
            self.commit()
            output, said = self.size()
            self.assertEqual(output, "twins=all\n")
            self.assertIn("couldn't be compared with main's", said)

    def test_each_function_on_the_way_to_an_executable_is_named(self):
        """If this fails, name the function in MODE in tools/ci/twins.py, or in APART above if it can't mix up two executables.

        This follows the calls from `run` and from the Rattle files that MODE has whole, but only into the four files whose
        functions it names. It doesn't know what a function does.
        """
        code = {it: re.sub(r'"(?:\\[\s\S]|[^"\\])*"|//.*', "", (ROOT / it).read_text()) for it in twins.MODE if it.endswith(".rt")}
        named = {Path(file).name: (file, names) for file, names in twins.MODE.items() if names}
        texts = {it: code[file] for it, (file, _) in named.items()}
        known = {it: set(re.findall(r"^ *(?:pub(?:\(crate\))? )?fn (\w+)", text, re.MULTILINE)) for it, text in texts.items()}

        def called(text, file=None):
            for owner, name in re.findall(r"(\w+::|\.|)\b([a-z_]\w*)(?=\(|::<|\))", text):
                for its in [it for it in known if name in known[it]]:
                    of_module = owner == f"{Path(its).stem}::"
                    of_arguments = its == "arguments.rt" and owner in (".", "Arguments::", "Self::")
                    if of_module or of_arguments or (not owner and (its == file or name not in known.get(file, ()))):
                        yield its, name

        waiting = [("main.rt", "run")]
        for file, text in code.items():
            waiting += [] if twins.MODE[file] else called(text)
        found = {file: set() for file in named}
        while waiting:
            file, name = waiting.pop()
            if name not in found[file]:
                found[file].add(name)
                if name not in APART[file]:
                    waiting += called(twins.function(texts[file], name), file)
        self.assertEqual({file: names - APART[file] for file, names in found.items()}, {it: {*named[it][1]} for it in named})
        self.assertEqual({file: APART[file] - names for file, names in found.items()}, {it: set() for it in named})

    def test_no_other_code_speaks_of_shared_steps(self):
        """If this fails, name the new function or file in MODE in tools/ci/twins.py, or here if it can't mix up executables.

        It finds only lines with one of the words below, in the command line's code and in Bazel's rules.
        """
        apart = {"pub has_twins: bool,", "has_twins: false,", "--each                    begin the options of one of several"}
        others = set()
        for folder, ending in (("rattle/compiler/cli", "rt"), ("rattle/bazel", "bzl"), ("rattle/bazel", "bazel")):
            for path in (ROOT / folder).rglob(f"*.{ending}"):
                file, text = str(path.relative_to(ROOT)), path.read_text(encoding="utf-8")
                names = twins.MODE.get(file)
                if names == ():
                    continue
                for name in names or ():
                    text = text.replace(twins.function(text, name), "")
                words = r"(?i:twin)|--each|&\[&?Arguments"  # the last is how a function gets several
                lines = [line.strip() for line in text.splitlines() if re.search(words, line)]
                others |= {f"{file}: {line}" for line in lines if not line.startswith("//") and not line.startswith(tuple(apart))}
        self.assertEqual(others, set())

    def test_check_runs_these_tests_if_what_they_read_changes(self):
        check = (ROOT / ".github/workflows/check.yml").read_text(encoding="utf-8")
        listed = check.partition("- name: Test the tools,")[2].partition("|| tools/dev/run_tests.py")[0].split()
        for file in [*twins.MODE, "rattle/compiler/cli"]:
            self.assertTrue(any(Path(file).is_relative_to(it) or fnmatch.fnmatch(file, it.strip("'")) for it in listed), file)


class FullRun(unittest.TestCase):
    def test_a_run_with_shared_steps_compares_some(self):
        jobs = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        job = jobs.partition("\n  test:\n")[2].partition("\n  before-a-merge:\n")[0]
        self.assertIn("--define=twins=together", tests.EVERYTHING)
        ran, compared = job.index('tools/ci/tests.py "$PART"'), job.index("tools/ci/twins.py ")
        self.assertLess(ran, compared)
        self.assertLess(job.index("name: Keep the results", ran), compared)
        # tests.py asks for shared steps on a large machine and where parts share proofs. A failed comparison has to fail the job.
        step = job[job.rindex("- name:", 0, compared) : compared]
        self.assertIn("if: ${{ inputs.machine || env.SHARING }}\n", step)
        self.assertIn("\n      SHARING: ${{ needs.compiler.outputs.sharing }}\n", job)
        self.assertIn("&& 'run' ||", job[job.index("CHECKED: >-") : ran])
        self.assertNotIn("continue-on-error", step)
        self.assertNotIn("cancelled()", step)

    def test_a_large_machine_compares_all_and_a_part_what_the_first_job_says(self):
        jobs = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertIn("HOW_MANY: ${{ !inputs.machine && needs.compiler.outputs.twins || 'all' }}\n", jobs)
        # Bazel's server is the one of the tests, with their limit on memory. If it is gone, the next one needs the limit too.
        self.assertIn('run: tools/ci/measure.py "twins-$PART" tools/ci/twins.py "$HOW_MANY"\n', jobs)
        first = jobs.partition("\n  compiler:\n")[2].partition("\n  compile-antt:\n")[0]
        self.assertIn("\n      twins: ${{ steps.twins.outputs.twins }}\n", first)
        step = first[first.index("id: twins") : first.index("twins.py size")]
        self.assertIn("if: ${{ steps.sharing.outputs.sharing }}\n", step)


if __name__ == "__main__":
    unittest.main()
