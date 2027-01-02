#!/usr/bin/env python3
"""How get-compiler builds what the tests run with. Programs of our own stand in for GitHub, for the published compiler and for
the steps of the bootstrap, so only the script's own decisions are tested here."""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from test_self_test import newer_bash

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / "tools/ci"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
DEFAULT, SWITCHED = 'stage3=("${o3[@]}")\n', "stage3=()\n"
O3 = "-O3 --profile compiler/cli/rattle/profile.txt"
LAST = "rattle-0000000000000001"

GH = """#!/bin/bash
case "$1 $2" in
  "release view") cat "$FAKE/published" ;;
  "release download") cp "$FAKE/release/${@: -1}" "${@: -3:1}" ;;
  "api repos/a/b/actions/artifacts?name="*)
    name=${2#*name=}
    cat "$FAKE/kept/${name%%&*}" 2> /dev/null || echo '{"artifacts": []}'
    ;;
  "api repos/a/b/actions/artifacts/7/zip") cat "$FAKE/kept/7.zip" ;;
  *) echo "unexpected: $*" >&2; exit 1 ;;
esac
"""

# What a stage makes says how it was built, and by what.
STEPS = """
image=build/result musl=target workspace=build/work
install() {
  if [ "$1" = -D ]; then shift; fi
  mkdir -p "$(dirname "$2")"
  cp "$1" "$2"
}
generate_sources() { :; }
compile_with_prover() { touch "$2/antt.shims" "$2/rattle.imports"; }
optimize() {
  echo "$*" >> "$FAKE/stages"
  echo "${*:3}" > "$2/how"
  if [[ "$*" == *" -O3 "* && -e $FAKE/o3-fails ]]; then
    echo "this stand-in can't do it" >&2
    return 1
  fi
}
link() { cp "$2/how" "$2/$3"; }
"""


@unittest.skipUnless(newer_bash() and shutil.which("zstd") and shutil.which("sha256sum"), "GitHub's machines have all three")
class GetCompiler(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.checkout, self.tools = self.folder / "checkout", self.folder / "tools"
        for path in ("checkout/rattle/bootstrap/mounts", "tools", "release", "kept", "bin"):
            (self.folder / path).mkdir(parents=True)
        for name in ("compiler-inputs", "get-compiler", "earlier.py"):
            shutil.copy(CI / name, self.tools)
        self.program("bin/gh", GH)
        self.program("checkout/rattle/bootstrap/mounts/generate.sh", "#!/bin/sh\n")
        (self.checkout / "rattle/bootstrap/steps.sh").write_text(STEPS)
        for words in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "--message", "first"]):
            subprocess.run([*GIT, *words], cwd=self.checkout, check=True)
        self.publish(LAST, b"the last one")

    def program(self, name, text):
        (self.folder / name).write_text(text)
        (self.folder / name).chmod(0o755)

    def name(self, kind=""):
        command = [self.tools / "compiler-inputs", *kind.split()]
        said = subprocess.run(command, cwd=self.checkout, check=True, capture_output=True, text=True).stdout.strip()
        return said if kind else f"rattle-{said}"

    def publish(self, name, text):
        """A compiler, and beside it an image made from just what the checkout has, so that nothing here needs Cargo."""
        members = {"antt": b"antt", "image": b"image", "antt.shims": b"", "rattle.imports": b""}
        members |= {"inputs": f"{self.name('image')}\n".encode(), "wide": f"{self.name('wide')}\n".encode()}
        with tarfile.open(fileobj=(packed := io.BytesIO()), mode="w") as file:
            for member, content in members.items():
                entry = tarfile.TarInfo(member)
                entry.size = len(content)
                file.addfile(entry, io.BytesIO(content))
        for file, content in ((f"{name}.zst", text), (f"{name}.kept.tar.zst", packed.getvalue())):
            with open(self.folder / "release" / file, "wb") as out:
                subprocess.run(["zstd", "-qc"], input=content, stdout=out, check=True)
        (self.folder / "release" / f"{name}.sha256").write_text(f"{hashlib.sha256(text).hexdigest()}  rattle\n")
        names = self.folder / "published"
        others = names.read_text().splitlines() if names.exists() else []
        names.write_text("".join(f"{it}\n" for it in [*(it for it in others if it != name), name]))

    def keep(self, name, text):
        """What a run of ours uploads under a name, as both workflows do with what get-compiler made."""
        with zipfile.ZipFile(self.folder / "kept/7.zip", "w") as file:
            file.writestr("rattle", text)
            file.writestr("built-with", f"{LAST}\n")
        digest = hashlib.sha256((self.folder / "kept/7.zip").read_bytes()).hexdigest()
        run = {"head_repository_id": 1, "repository_id": 1, "id": 70}
        artifact = {"id": 7, "digest": f"sha256:{digest}", "expired": False, "workflow_run": run}
        (self.folder / "kept" / name).write_text(json.dumps({"artifacts": [artifact]}))

    def switch(self, to):
        """The script as a commit sets it. The image beside the published compiler still fits, as its own edit isn't tested here."""
        script = self.tools / "get-compiler"
        text = (CI / "get-compiler").read_text(encoding="utf-8")
        self.assertEqual(text.count(DEFAULT), 1)
        script.write_text(text.replace(DEFAULT, to), encoding="utf-8")
        self.publish(LAST, b"the last one")

    def run_it(self, *words):
        """The script's result on a new machine: its status, all it said, the compiler if there is one, and its stages."""
        build, stages = self.checkout / "rattle/build", self.folder / "stages"
        shutil.rmtree(build, ignore_errors=True)
        stages.unlink(missing_ok=True)
        path = f"{self.folder / 'bin'}:{os.environ['PATH']}"
        settings = {**os.environ, "PATH": path, "GITHUB_REPOSITORY": "a/b", "FAKE": str(self.folder)}
        command = ["bash", self.tools / "get-compiler", self.checkout, *words]
        done = subprocess.run(command, env=settings, capture_output=True, text=True)
        made = (build / "rattle").read_text().strip() if (build / "rattle").exists() else None
        return done.returncode, done.stdout + done.stderr, made, stages.read_text().splitlines() if stages.exists() else []

    def test_a_new_compiler_is_built_at_o3_and_made_again_in_the_same_way(self):
        for words in (["finished"], ["trial"], [""], ["compare", LAST], ["", LAST]):
            with self.subTest(words=words):
                status, said, made, stages = self.run_it(*words)
                self.assertEqual((status, made, stages), (0, O3, [f"build/last build/stage3 {O3}"]), said)
                self.assertEqual((self.checkout / "rattle/build/built-with").read_text(), f"{LAST}\n")
                self.assertNotIn("error", said)

    def test_a_release_still_goes_through_a_dev_build(self):
        status, said, made, stages = self.run_it("release")
        self.assertEqual((status, made), (0, O3), said)
        expected = ["build/last build/stage3", f"build/stage3/rattle build/stage4 {O3}", f"build/stage4/rattle build/stage5 {O3}"]
        self.assertEqual(stages, expected)

    def test_an_unchanged_compiler_is_the_published_one(self):
        self.publish(self.name(), b"the published one")
        for words in (["finished"], ["trial"], [""]):
            with self.subTest(words=words):
                status, said, made, stages = self.run_it(*words)
                self.assertEqual((status, made, stages), (0, "the published one", []), said)
                self.assertFalse((self.checkout / "rattle/build/built-with").exists())

    def test_without_a_published_one_it_says_why_it_builds_none(self):
        (self.folder / "published").write_text("")
        for words in (["finished"], ["trial"], [""], ["release"]):
            with self.subTest(words=words):
                status, said, made, stages = self.run_it(*words)
                self.assertEqual((status, made, stages), (1, None, []), said)
                self.assertIn("error: no compiler is published", said)

    def test_a_failure_at_o3_is_an_error_and_leaves_no_compiler(self):
        (self.folder / "o3-fails").touch()
        for words in (["finished"], ["trial"], [""], ["compare", LAST]):
            with self.subTest(words=words):
                status, said, made, stages = self.run_it(*words)
                # One try and no dev build after it.
                self.assertEqual((status, made, stages), (1, None, [f"build/last build/stage3 {O3}"]), said)
                self.assertIn(f"error: {LAST} didn't build {self.name()} at O3", said)
                self.assertIn("stage3=() in tools/ci/get-compiler", said)

    def test_a_failure_leaves_no_compiler_of_an_earlier_run_either(self):
        # `finished` unpacks a kept one first, and only then sees that a compiler built it which is no longer among the last two.
        self.keep(self.name(), "an older one")
        for number in (2, 3):
            self.publish(f"rattle-000000000000000{number}", b"a later one")
        (self.folder / "o3-fails").touch()
        status, said, made, _ = self.run_it("finished")
        self.assertEqual((status, made), (1, None), said)

    def test_the_switch_asks_for_a_dev_build_under_another_name(self):
        (self.folder / "o3-fails").touch()
        names = {self.name()}
        self.switch(SWITCHED)
        names.add(self.name())
        self.assertEqual(len(names), 2)
        for words in (["finished"], ["trial"], [""], ["compare", LAST]):
            with self.subTest(words=words):
                status, said, made, stages = self.run_it(*words)
                self.assertEqual((status, made, stages), (0, "", ["build/last build/stage3"]), said)
                self.assertNotIn("error", said)

    def test_neither_kind_takes_a_kept_one_of_the_other(self):
        for kind, other, made_anew in ((DEFAULT, SWITCHED, O3), (SWITCHED, DEFAULT, "")):
            self.switch(other)
            self.keep(self.name(), "kept")
            for mode in ("finished", "trial"):
                with self.subTest(kind=kind, mode=mode):
                    self.switch(other)
                    self.assertEqual(self.run_it(mode)[2:], ("kept", []))  # the same kind does take it
                    self.switch(kind)
                    status, said, made, _ = self.run_it(mode)
                    self.assertEqual((status, made), (0, made_anew), said)


class Workflow(unittest.TestCase):
    def test_a_run_keeps_a_compiler_only_if_it_was_built(self):
        # A step without always() or its like is left out once an earlier one has failed.
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        steps = [step for step in re.split(r"\n(?=      - )", text) if "\n            rattle/build/rattle\n" in step]
        names = re.findall(r"\n          name: (.*)", "".join(steps))
        self.assertEqual(names, ["${{ steps.build.outputs.name }}", "compiler", "${{ steps.build.outputs.name }}"])
        for step in steps:
            self.assertNotRegex(step, r"\b(always|failure|cancelled)\(\)|continue-on-error")
        # Both jobs name it by the script that get-compiler goes by, before they call that.
        self.assertEqual(text.count("compiler=$(tools/ci/compiler-inputs)\n          printf '%s\\n' \"name=rattle-$compiler\""), 2)


if __name__ == "__main__":
    unittest.main()
